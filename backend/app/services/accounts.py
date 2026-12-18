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
    """A problem the user can fix; the message is shown as it is.

    `code` is stable for API clients (`email_taken`, `password_too_short`...); `field`
    names the form field the problem belongs to, if any.
    """

    def __init__(self, message: str, code: str = "invalid_account", field: str | None = None):
        super().__init__(message)
        self.code = code
        self.field = field


class FieldError(AccountError):
    """An AccountError tied to one field of a form."""

    def __init__(self, message: str, field: str, code: str = "invalid_account"):
        super().__init__(message, code, field)


@dataclass
class LoggedUser:
    id: int
    email: str
    avatar_file: str | None = None

    @property
    def initial(self) -> str:
        """First letter of the email, shown in the avatar without a picture."""
        return self.email[:1].upper()


@dataclass
class Login:
    user: LoggedUser
    token: str  # give it to the client; never stored in clear


def normalize_email(email: str) -> str:
    email = email.strip().lower()
    if len(email) > 254 or not EMAIL_RE.match(email):
        raise FieldError("Invalid email address.", "email", "invalid_email")
    return email


def _check_password(password: str) -> None:
    if len(password) < MIN_PASSWORD:
        raise FieldError(
            f"The password must have at least {MIN_PASSWORD} characters.",
            "password",
            "password_too_short",
        )
    if len(password) > MAX_PASSWORD:
        raise FieldError(
            f"The password must have at most {MAX_PASSWORD} characters.",
            "password",
            "password_too_long",
        )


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
            raise FieldError(
                "An account with this email already exists.", "email", "email_taken"
            ) from None
        return LoggedUser(user.id, user.email)

    def login(self, email: str, password: str) -> Login:
        error = AccountError("Wrong email or password.", "invalid_credentials")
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
        return Login(LoggedUser(user.id, user.email, user.avatar_file), token)

    def current_user(self, token: str | None) -> LoggedUser | None:
        if not token:
            return None
        user = self.users.user_for_session(hash_token(token))
        return LoggedUser(user.id, user.email, user.avatar_file) if user else None

    def change_password(
        self, user_id: int, current: str, new: str, keep_token: str | None = None
    ) -> int:
        """Checks the current password, saves the new one and ends the other sessions.

        Returns how many other sessions were closed. Raises AccountError with `field`
        set to the form field the problem belongs to.
        """
        user = self.users.get(user_id)
        try:
            _hasher.verify(user.password_hash, current)
        except (VerificationError, InvalidHashError):
            raise FieldError(
                "The current password is wrong.", "current_password", "wrong_password"
            ) from None
        try:
            _check_password(new)
        except AccountError as e:
            raise FieldError(str(e), "new_password", e.code) from None
        if new == current:
            raise FieldError(
                "The new password must be different from the current one.",
                "new_password",
                "same_password",
            )
        self.users.update_password_hash(user_id, _hasher.hash(new))
        return self.users.delete_other_sessions(
            user_id, hash_token(keep_token) if keep_token else None
        )

    def set_avatar(self, user_id: int, avatar_file: str | None) -> str | None:
        """Returns the previous picture's file name."""
        return self.users.set_avatar(user_id, avatar_file)

    def logout(self, token: str) -> None:
        self.users.delete_session(hash_token(token))
