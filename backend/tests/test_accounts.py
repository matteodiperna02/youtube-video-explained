"""Registration, login and sessions (RF-10, RNF-8)."""

from datetime import timedelta

import pytest
from sqlalchemy import select

from app.db.models import Session, User, utcnow
from app.db.repositories import UserRepository
from app.services.accounts import AccountError, AccountService, hash_token

PASSWORD = "correct horse battery"


@pytest.fixture
def accounts(db):
    return AccountService(UserRepository(db), session_days=30)


def test_register_normalizes_email_and_hashes_password(accounts, db):
    user = accounts.register("  Ada@Example.COM ", PASSWORD)

    assert user.email == "ada@example.com"
    with db() as s:
        stored = s.scalar(select(User.password_hash))
    assert stored.startswith("$argon2id$")
    assert PASSWORD not in stored


@pytest.mark.parametrize("email", ["", "ada", "ada@", "@example.com", "ada@example", "a b@c.de"])
def test_register_rejects_invalid_emails(accounts, email):
    with pytest.raises(AccountError, match="Invalid email"):
        accounts.register(email, PASSWORD)


@pytest.mark.parametrize("password", ["short", "x" * 129])
def test_register_rejects_bad_passwords(accounts, password):
    with pytest.raises(AccountError, match="password"):
        accounts.register("ada@example.com", password)


def test_email_registered_once(accounts):
    accounts.register("ada@example.com", PASSWORD)
    with pytest.raises(AccountError, match="already exists"):
        accounts.register("ADA@example.com", PASSWORD)


def test_login_creates_a_session_stored_as_hash(accounts, db):
    accounts.register("ada@example.com", PASSWORD)

    login = accounts.login("ADA@example.com", PASSWORD)

    assert login.user.email == "ada@example.com"
    with db() as s:
        session = s.scalar(select(Session))
    assert session.token_hash == hash_token(login.token) != login.token
    assert timedelta(days=29) < session.expires_at - utcnow() <= timedelta(days=30)
    assert accounts.current_user(login.token) == login.user


@pytest.mark.parametrize(
    ("email", "password"),
    [("ada@example.com", "wrong password"), ("nobody@example.com", PASSWORD), ("bad", PASSWORD)],
)
def test_login_errors_do_not_reveal_which_part_is_wrong(accounts, email, password):
    accounts.register("ada@example.com", PASSWORD)
    with pytest.raises(AccountError, match="^Wrong email or password.$"):
        accounts.login(email, password)


def test_logout_and_unknown_tokens(accounts):
    accounts.register("ada@example.com", PASSWORD)
    login = accounts.login("ada@example.com", PASSWORD)

    accounts.logout(login.token)

    assert accounts.current_user(login.token) is None
    assert accounts.current_user("made-up") is None
    assert accounts.current_user(None) is None


def test_expired_session_is_not_valid(db):
    accounts = AccountService(UserRepository(db), session_days=0)
    accounts.register("ada@example.com", PASSWORD)
    login = accounts.login("ada@example.com", PASSWORD)

    assert accounts.current_user(login.token) is None


def test_old_hashes_are_upgraded_at_login(accounts, db):
    from argon2 import PasswordHasher

    weak = PasswordHasher(time_cost=1, memory_cost=8 * 1024).hash(PASSWORD)
    UserRepository(db).create("ada@example.com", weak)

    accounts.login("ada@example.com", PASSWORD)

    with db() as s:
        assert s.scalar(select(User.password_hash)) != weak
    accounts.login("ada@example.com", PASSWORD)  # the new hash still works
