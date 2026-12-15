"""Use cases "register", "login", "logout", "who is logged in" (RF-10, RNF-8).

Shared by the CLI (token kept in a file) and the web app of Phase 6 (token in a
cookie). Passwords are hashed with Argon2id; session tokens are random and only
their SHA-256 is stored in the database.
"""

import hashlib
import re
import secrets
from dataclasses import dataclass
from datetime import timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy.exc import IntegrityError

from app.db.models import utcnow
from app.db.repositories import UserRepository

MIN_PASSWORD = 8
MAX_PASSWORD = 128  # Argon2 has no limit, but a 1 MB "password" is only a way to waste CPU
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

_hasher = PasswordHasher()  # Argon2id with the library's recommended parameters
# Verified when the email does not exist, so that "unknown email" and "wrong
# password" take the same time and cannot be told apart.
_DUMMY_HASH = _hasher.hash("not-a-real-password")


class AccountError(Exception):
    """A problem the user can fix; the message is shown as it is."""


@dataclass
class LoggedUser:
    id: int
    email: str


@dataclass
class Login:
    user: LoggedUser
    token: str  # give it to the client; never stored in clear


def normalize_email(email: str) -> str:
    email = email.strip().lower()
    if len(email) > 254 or not EMAIL_RE.match(email):
        raise AccountError("Invalid email address.")
    return email


def _check_password(password: str) -> None:
    if len(password) < MIN_PASSWORD:
        raise AccountError(f"The password must have at least {MIN_PASSWORD} characters.")
    if len(password) > MAX_PASSWORD:
        raise AccountError(f"The password must have at most {MAX_PASSWORD} characters.")


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class AccountService:
    def __init__(self, users: UserRepository, session_days: int = 30):
        self.users = users
        self.session_days = session_days

    def register(self, email: str, password: str) -> LoggedUser:
        email = normalize_email(email)
        _check_password(password)
        try:
            user = self.users.create(email, _hasher.hash(password))
        except IntegrityError:
            raise AccountError("An account with this email already exists.") from None
        return LoggedUser(user.id, user.email)

    def login(self, email: str, password: str) -> Login:
        error = AccountError("Wrong email or password.")
        try:
            email = normalize_email(email)
        except AccountError:
            raise error from None
        user = self.users.get_by_email(email)
        try:
            _hasher.verify(user.password_hash if user else _DUMMY_HASH, password)
        except (VerificationError, InvalidHashError):
            raise error from None
        if user is None:
            raise error
        if _hasher.check_needs_rehash(user.password_hash):
            # The library's parameters got stronger: update the hash now that we have the password.
            self.users.update_password_hash(user.id, _hasher.hash(password))

        token = secrets.token_urlsafe(32)
        expires = utcnow() + timedelta(days=self.session_days)
        self.users.create_session(user.id, hash_token(token), expires)
        return Login(LoggedUser(user.id, user.email), token)

    def current_user(self, token: str | None) -> LoggedUser | None:
        if not token:
            return None
        user = self.users.user_for_session(hash_token(token))
        return LoggedUser(user.id, user.email) if user else None

    def logout(self, token: str) -> None:
        self.users.delete_session(hash_token(token))
