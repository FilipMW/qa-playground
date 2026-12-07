"""Users and authentication: register, log in, current user, update.

Invalid bodies are sent with `request()`, not with the typed methods: the request models refuse
a missing field or a bad email before anything is sent.
"""
from collections.abc import Generator

import httpx
import pytest

from qa.api import ConduitApi, UserAccount
from qa.assertions import expect_error, expect_ok
from qa.builders.conduit import PASSWORD, new_user
from qa.models.conduit import UserInResponse

TOKEN_STATUS_BUG = (
    "BUG: the spec says a request that needs a token and has no valid one gets 401 Unauthorized; "
    "this backend gives 403 Forbidden."
)


class RawAuthorization(httpx.Auth):
    """Sends the `Authorization` header exactly as given, for headers the API client never builds."""

    def __init__(self, value: str) -> None:
        self.value = value

    def auth_flow(self, request: httpx.Request) -> Generator[httpx.Request, httpx.Response]:
        request.headers["Authorization"] = self.value
        yield request


@pytest.mark.jira("RW-101")
def test_register_returns_token(api: ConduitApi) -> None:
    account = new_user()

    user = expect_ok(api.register(account), UserInResponse, status=201).user

    assert (user.username, user.email) == (account.username, account.email)
    assert user.token


@pytest.mark.jira("RW-101")
def test_register_duplicate_email_is_rejected(api: ConduitApi, user: UserAccount) -> None:
    duplicate = new_user()
    duplicate.email = user.email

    expect_error(api.register(duplicate), 400, "email")


@pytest.mark.jira("RW-101")
def test_register_duplicate_username_is_rejected(api: ConduitApi, user: UserAccount) -> None:
    duplicate = new_user()
    duplicate.username = user.username

    expect_error(api.register(duplicate), 400, "username")


@pytest.mark.jira("RW-101")
@pytest.mark.parametrize("missing", ["username", "email", "password"])
def test_register_without_a_required_field_gives_422(api: ConduitApi, missing: str) -> None:
    account = new_user()
    fields = {"username": account.username, "email": account.email, "password": account.password}
    del fields[missing]

    errors = expect_error(api.request("POST", "/users", json={"user": fields}, authenticated=False), 422)

    assert [error["loc"][-1] for error in errors] == [missing]


@pytest.mark.jira("RW-101")
def test_register_with_an_invalid_email_gives_422(api: ConduitApi) -> None:
    account = new_user()
    fields = {"username": account.username, "email": "not-an-email", "password": account.password}

    expect_error(api.request("POST", "/users", json={"user": fields}, authenticated=False), 422, "not a valid email")


@pytest.mark.jira("RW-102")
def test_login_with_valid_credentials(api: ConduitApi, user: UserAccount) -> None:
    logged_in = expect_ok(api.login(user.email, user.password), UserInResponse).user

    assert logged_in.username == user.username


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


@pytest.mark.jira("RW-103")
@pytest.mark.parametrize("field", ["username", "email"])
def test_update_to_a_taken_username_or_email_is_rejected(
    auth_api: ConduitApi, user: UserAccount, other_api: ConduitApi, field: str
) -> None:
    taken = getattr(other_api.user, field)

    expect_error(auth_api.update_user(**{field: taken}), 400, f"{field} already exists")

    current = expect_ok(auth_api.current_user(), UserInResponse).user
    assert getattr(current, field) == getattr(user, field)


@pytest.mark.jira("RW-103")
def test_update_with_an_image_that_is_not_a_url_gives_422(auth_api: ConduitApi) -> None:
    errors = expect_error(auth_api.request("PUT", "/user", json={"user": {"image": "not a url"}}), 422)

    assert [error["loc"][-1] for error in errors] == ["image"]


@pytest.mark.xfail(
    strict=True,
    reason="BUG: spec says {'errors': {'body': [...]}}, backend returns {'errors': [...]}. "
    "This is the root cause of the blank login page (see tests/component/ui/test_login.py).",
)
def test_login_error_body_follows_spec(api: ConduitApi, user: UserAccount) -> None:
    body = api.login(user.email, "wrong").json()

    assert isinstance(body["errors"], dict)
    assert all(isinstance(messages, list) for messages in body["errors"].values())


@pytest.mark.xfail(strict=True, reason=TOKEN_STATUS_BUG)
def test_request_without_a_token_gets_401(api: ConduitApi) -> None:
    expect_error(api.current_user(), 401)


@pytest.mark.xfail(strict=True, reason=TOKEN_STATUS_BUG)
@pytest.mark.parametrize(
    "authorization",
    [
        pytest.param("{token}", id="no Token prefix"),
        pytest.param("Bearer {token}", id="Bearer prefix"),
        pytest.param("Token not-a-jwt", id="invalid token"),
    ],
)
def test_request_with_an_invalid_token_gets_401(api: ConduitApi, user: UserAccount, authorization: str) -> None:
    api.auth = RawAuthorization(authorization.format(token=user.token))

    expect_error(api.current_user(), 401)
