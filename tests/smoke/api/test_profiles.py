"""Smoke: profiles and following. `other_api` is a second user who looks at and follows `user`."""
import pytest

from qa.api import ConduitApi, UserAccount
from qa.assertions import expect_ok
from qa.models.conduit import ProfileInResponse


@pytest.mark.operation("GET /api/profiles/{username}")
def test_get_profile(other_api: ConduitApi, user: UserAccount) -> None:
    profile = expect_ok(other_api.get_profile(user.username), ProfileInResponse).profile

    assert profile.username == user.username


@pytest.mark.operation("POST /api/profiles/{username}/follow")
def test_follow(other_api: ConduitApi, user: UserAccount) -> None:
    profile = expect_ok(other_api.follow(user.username), ProfileInResponse).profile

    assert profile.following is True


@pytest.mark.operation("DELETE /api/profiles/{username}/follow")
def test_unfollow(other_api: ConduitApi, user: UserAccount) -> None:
    expect_ok(other_api.follow(user.username), ProfileInResponse)

    profile = expect_ok(other_api.unfollow(user.username), ProfileInResponse).profile

    assert profile.following is False
