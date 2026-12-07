"""E2E: changing your credentials, and what happens to the old ones.

The token is a JWT that holds only the username, so a new username needs a new token. These paths
take several steps: change something, then check both the old and the new credentials.
"""
from dataclasses import replace

import pytest

from qa.api import ConduitApi, UserAccount
from qa.assertions import expect_error, expect_ok
from qa.builders.conduit import new_user
from qa.models.conduit import UserInResponse
from qa.utils.config import Settings

# The spec says 401; the backend answers 403 (the token-status bug in tests/component/api/test_users.py).
# These paths only care that the token is refused, so either counts.
REFUSED = (401, 403)


@pytest.mark.jira("RW-103")
def test_after_a_username_change_only_the_new_token_works(auth_api: ConduitApi, user: UserAccount, settings: Settings) -> None:
    renamed = expect_ok(auth_api.update_user(username=f"{user.username}_new"), UserInResponse).user
    assert renamed.token != user.token

    with ConduitApi(settings.conduit_url, token=renamed.token, timeout=settings.http_timeout) as renamed_api:
        assert expect_ok(renamed_api.current_user(), UserInResponse).user.username == renamed.username
    assert auth_api.current_user().status_code in REFUSED  # auth_api still sends the old token


@pytest.mark.xfail(
    strict=True,
    reason="BUG: the token holds only the username, so after a rename the old token logs in whoever "
    "registers that username next: a takeover of the newcomer's account.",
)
def test_an_old_token_does_not_log_in_the_next_owner_of_the_username(
    api: ConduitApi, auth_api: ConduitApi, user: UserAccount
) -> None:
    expect_ok(auth_api.update_user(username=f"{user.username}_new"), UserInResponse)
    newcomer = replace(new_user(), username=user.username)
    expect_ok(api.register(newcomer), UserInResponse, status=201)

    response = auth_api.current_user()  # the old token, now naming the newcomer

    assert response.status_code in REFUSED, f"the old token was accepted: {response.text}"


@pytest.mark.jira("RW-103")
def test_after_a_password_change_only_the_new_password_logs_in(api: ConduitApi, auth_api: ConduitApi, user: UserAccount) -> None:
    new_password = f"{user.password}-changed"

    expect_ok(auth_api.update_user(password=new_password), UserInResponse)

    expect_error(api.login(user.email, user.password), 400)
    assert expect_ok(api.login(user.email, new_password), UserInResponse).user.username == user.username
