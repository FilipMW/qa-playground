"""Article lists: the global list (/articles) and the personal feed (/articles/feed)."""
from collections.abc import Callable

import pytest

from qa.api import ConduitApi, UserAccount
from qa.assertions import expect_error, expect_ok
from qa.builders.conduit import new_article
from qa.models.conduit import ArticleInResponse, ListOfArticlesInResponse, ProfileInResponse


@pytest.mark.jira("RW-501")
def test_feed_shows_only_followed_authors(api_factory: Callable[[], ConduitApi]) -> None:
    reader, followed, not_followed = api_factory(), api_factory(), api_factory()
    expect_ok(reader.follow(followed.user.username), ProfileInResponse)
    wanted = expect_ok(followed.create_article(new_article()), ArticleInResponse, status=201).article
    expect_ok(not_followed.create_article(new_article()), ArticleInResponse, status=201)

    feed = expect_ok(reader.feed(), ListOfArticlesInResponse).articles

    assert [a.slug for a in feed] == [wanted.slug]


@pytest.mark.xfail(
    # Not strict: the list has no sort order at all, so the right order can come back by chance,
    # and a pass doesn't mean the bug is fixed.
    strict=False,
    reason="BUG: GET /articles has no ORDER BY, so the order is whatever Postgres returns: usually "
    "oldest-first, sometimes not. The spec says most recent first. New articles end up on the last "
    "page of the global feed.",
)
def test_global_feed_is_newest_first(auth_api: ConduitApi, user: UserAccount) -> None:
    first = expect_ok(auth_api.create_article(new_article()), ArticleInResponse, status=201).article
    second = expect_ok(auth_api.create_article(new_article()), ArticleInResponse, status=201).article

    listed = expect_ok(auth_api.list_articles(author=user.username), ListOfArticlesInResponse).articles

    assert [a.slug for a in listed] == [second.slug, first.slug]


def test_anonymous_user_has_no_feed(api: ConduitApi) -> None:
    expect_error(api.feed(), 403, "authentication required")


@pytest.mark.jira("RW-501")
def test_feed_is_empty_for_a_user_who_follows_nobody(auth_api: ConduitApi) -> None:
    assert expect_ok(auth_api.feed(), ListOfArticlesInResponse).articles == []


@pytest.mark.jira("RW-501")
def test_feed_offset_skips_articles_and_limit_caps_the_page(api_factory: Callable[[], ConduitApi]) -> None:
    reader, author = api_factory(), api_factory()
    expect_ok(reader.follow(author.user.username), ProfileInResponse)
    for _ in range(3):
        expect_ok(author.create_article(new_article()), ArticleInResponse, status=201)

    page = expect_ok(reader.feed(limit=2, offset=2), ListOfArticlesInResponse).articles

    assert len(page) == 1
