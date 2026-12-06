"""Users and authentication: register, log in, current user, update.

TODO:
  - a duplicate username is rejected (400), like the duplicate email below
  - registering without email or password gives 422; parametrize over the missing field
  - the spec says a request without a token gets 401, this backend gives 403.
    Record it as a strict xfail, like test_login_error_body_follows_spec.
"""
import pytest

from qa.api import ConduitApi, UserAccount
from qa.assertions import expect_error, expect_ok
from qa.builders.conduit import PASSWORD, new_user
from qa.models.conduit import UserInResponse


@pytest.mark.jira("RW-101")
def test_register_returns_token(api: ConduitApi) -> None:
    account = new_user()

    user = expect_ok(api.register(account), UserInResponse, status=201).user

    assert (user.username, user.email) == (account.username, account.email)
    assert user.token


@pytest.mark.jira("RW-102")
def test_login_with_valid_credentials(api: ConduitApi, user: UserAccount) -> None:
    logged_in = expect_ok(api.login(user.email, user.password), UserInResponse).user

    assert logged_in.username == user.username


@pytest.mark.jira("RW-101")
def test_register_duplicate_email_is_rejected(api: ConduitApi, user: UserAccount) -> None:
    duplicate = new_user()
    duplicate.email = user.email

    expect_error(api.register(duplicate), 400, "email")


@pytest.mark.jira("RW-102")
def test_login_with_unknown_email_fails(api: ConduitApi) -> None:
    expect_error(api.login("nobody@example.com", PASSWORD), 400)


@pytest.mark.jira("RW-102")
def test_login_with_wrong_password_fails(api: ConduitApi, user: UserAccount) -> None:
    expect_error(api.login(user.email, "wrong-password"), 400)


def test_current_user_requires_auth(api: ConduitApi) -> None:
    expect_error(api.current_user(), 403, "authentication required")


def test_current_user_with_token(auth_api: ConduitApi, user: UserAccount) -> None:
    current = expect_ok(auth_api.current_user(), UserInResponse).user

    assert current.email == user.email


@pytest.mark.jira("RW-103")
def test_update_changes_only_given_fields(auth_api: ConduitApi, user: UserAccount) -> None:
    updated = expect_ok(auth_api.update_user(bio="I test things"), UserInResponse).user

    assert updated.bio == "I test things"
    assert (updated.username, updated.email) == (user.username, user.email)
    assert expect_ok(auth_api.current_user(), UserInResponse).user.bio == "I test things"  # stored, not just echoed


@pytest.mark.xfail(
    strict=True,
    reason="BUG: spec says {'errors': {'body': [...]}}, backend returns {'errors': [...]}. "
    "This is the root cause of the blank login page (see tests/component/ui/test_login.py).",
)
def test_login_error_body_follows_spec(api: ConduitApi, user: UserAccount) -> None:
    body = api.login(user.email, "wrong").json()

    assert isinstance(body["errors"], dict)
    assert all(isinstance(messages, list) for messages in body["errors"].values())
