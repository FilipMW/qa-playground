"""Profiles and following."""
from collections.abc import Callable

import httpx
import pytest

from qa.api import ConduitApi, UserAccount
from qa.assertions import expect_error, expect_ok
from qa.builders.conduit import UNKNOWN_USERNAME
from qa.models.conduit import ProfileInResponse


@pytest.mark.jira("RW-601")
def test_get_profile_anonymously(api: ConduitApi, user: UserAccount) -> None:
    profile = expect_ok(api.get_profile(user.username), ProfileInResponse).profile

    assert profile.username == user.username
    assert profile.following is False  # nobody is logged in, so nobody follows


@pytest.mark.jira("RW-602")
def test_follow_shows_in_profile(other_api: ConduitApi, api: ConduitApi, user: UserAccount) -> None:
    assert expect_ok(other_api.follow(user.username), ProfileInResponse).profile.following is True

    # `following` is per viewer: true for the follower, still false for anyone else.
    assert expect_ok(other_api.get_profile(user.username), ProfileInResponse).profile.following is True
    assert expect_ok(api.get_profile(user.username), ProfileInResponse).profile.following is False


@pytest.mark.jira("RW-602")
def test_unfollow_shows_in_profile(other_api: ConduitApi, user: UserAccount) -> None:
    expect_ok(other_api.follow(user.username), ProfileInResponse)

    assert expect_ok(other_api.unfollow(user.username), ProfileInResponse).profile.following is False
    assert expect_ok(other_api.get_profile(user.username), ProfileInResponse).profile.following is False


@pytest.mark.jira("RW-602")
def test_following_twice_is_rejected(other_api: ConduitApi, user: UserAccount) -> None:
    expect_ok(other_api.follow(user.username), ProfileInResponse)

    expect_error(other_api.follow(user.username), 400, "follow this user already")


@pytest.mark.jira("RW-602")
def test_unfollowing_someone_not_followed_is_rejected(other_api: ConduitApi, user: UserAccount) -> None:
    expect_error(other_api.unfollow(user.username), 400, "don't follow this user")


@pytest.mark.jira("RW-602")
@pytest.mark.parametrize("action", [ConduitApi.follow, ConduitApi.unfollow], ids=["follow", "unfollow"])
def test_cannot_follow_or_unfollow_yourself(
    auth_api: ConduitApi, user: UserAccount, action: Callable[[ConduitApi, str], httpx.Response]
) -> None:
    expect_error(action(auth_api, user.username), 400, "him self")


@pytest.mark.parametrize(
    "action",
    [
        pytest.param(ConduitApi.get_profile, id="get", marks=pytest.mark.jira("RW-601")),
        pytest.param(ConduitApi.follow, id="follow", marks=pytest.mark.jira("RW-602")),
        pytest.param(ConduitApi.unfollow, id="unfollow", marks=pytest.mark.jira("RW-602")),
    ],
)
def test_an_unknown_user_gives_404(auth_api: ConduitApi, action: Callable[[ConduitApi, str], httpx.Response]) -> None:
    expect_error(action(auth_api, UNKNOWN_USERNAME), 404, "user does not exist")
