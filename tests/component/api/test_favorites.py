"""Favourites."""
import pytest

from qa.api import ConduitApi
from qa.assertions import expect_error, expect_ok
from qa.builders.conduit import UNKNOWN_SLUG
from qa.models.conduit import ArticleForResponse, ArticleInResponse, ListOfArticlesInResponse


@pytest.mark.jira("RW-401")
def test_favorite_article(other_api: ConduitApi, article: ArticleForResponse) -> None:
    favorited = expect_ok(other_api.favorite(article.slug), ArticleInResponse).article

    assert favorited.favorited is True
    assert favorited.favorites_count == 1


@pytest.mark.jira("RW-401")
def test_unfavorite_restores_count(other_api: ConduitApi, api: ConduitApi, article: ArticleForResponse) -> None:
    expect_ok(other_api.favorite(article.slug), ArticleInResponse)

    unfavorited = expect_ok(other_api.unfavorite(article.slug), ArticleInResponse).article

    assert unfavorited.favorited is False
    assert expect_ok(api.get_article(article.slug), ArticleInResponse).article.favorites_count == 0


@pytest.mark.jira("RW-401")
def test_favoriting_twice_is_rejected_and_counts_once(other_api: ConduitApi, api: ConduitApi, article: ArticleForResponse) -> None:
    expect_ok(other_api.favorite(article.slug), ArticleInResponse)

    expect_error(other_api.favorite(article.slug), 400, "already marked")

    assert expect_ok(api.get_article(article.slug), ArticleInResponse).article.favorites_count == 1


@pytest.mark.jira("RW-401")
def test_unfavoriting_an_article_that_is_not_favorited_is_rejected(other_api: ConduitApi, article: ArticleForResponse) -> None:
    expect_error(other_api.unfavorite(article.slug), 400, "not favorited")


@pytest.mark.jira("RW-401")
def test_favoriting_an_unknown_article_gives_404(auth_api: ConduitApi) -> None:
    expect_error(auth_api.favorite(UNKNOWN_SLUG), 404, "article does not exist")


@pytest.mark.jira("RW-401")
def test_filter_articles_by_who_favorited_them(other_api: ConduitApi, api: ConduitApi, article: ArticleForResponse) -> None:
    expect_ok(other_api.favorite(article.slug), ArticleInResponse)

    listed = expect_ok(api.list_articles(favorited=other_api.user.username), ListOfArticlesInResponse).articles

    assert [a.slug for a in listed] == [article.slug]


def test_anonymous_user_cannot_favorite(api: ConduitApi, article: ArticleForResponse) -> None:
    expect_error(api.favorite(article.slug), 403, "authentication required")
