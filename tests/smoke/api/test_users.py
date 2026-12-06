"""Smoke: sign-up, log-in and the current user. Each test makes one call and checks its status and
its body against the spec's model."""
import pytest

from qa.api import ConduitApi, UserAccount
from qa.assertions import expect_ok
from qa.builders.conduit import new_user
from qa.models.conduit import UserInResponse


@pytest.mark.operation("POST /api/users")
def test_register(api: ConduitApi) -> None:
    account = new_user()

    registered = expect_ok(api.register(account), UserInResponse, status=201).user

    assert registered.username == account.username


@pytest.mark.operation("POST /api/users/login")
def test_login(api: ConduitApi, user: UserAccount) -> None:
    logged_in = expect_ok(api.login(user.email, user.password), UserInResponse).user

    assert logged_in.username == user.username


@pytest.mark.operation("GET /api/user")
def test_current_user(auth_api: ConduitApi, user: UserAccount) -> None:
    current = expect_ok(auth_api.current_user(), UserInResponse).user

    assert current.username == user.username


@pytest.mark.operation("PUT /api/user")
def test_update_user(auth_api: ConduitApi) -> None:
    bio = "Smoke test"

    updated = expect_ok(auth_api.update_user(bio=bio), UserInResponse).user

    assert updated.bio == bio
