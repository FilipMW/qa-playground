"""Smoke: articles, the feed and favourites. `article` is published by `user` for each test."""
import pytest

from qa.api import ConduitApi
from qa.assertions import expect_no_content, expect_ok
from qa.builders.conduit import new_article
from qa.models.conduit import ArticleForResponse, ArticleInResponse, ListOfArticlesInResponse


@pytest.mark.operation("GET /api/articles")
def test_list_articles(api: ConduitApi) -> None:
    listed = expect_ok(api.list_articles(limit=5), ListOfArticlesInResponse)

    assert len(listed.articles) <= 5


@pytest.mark.operation("GET /api/articles/feed")
def test_feed(auth_api: ConduitApi) -> None:
    expect_ok(auth_api.feed(limit=5), ListOfArticlesInResponse)


@pytest.mark.operation("POST /api/articles")
def test_create_article(auth_api: ConduitApi) -> None:
    data = new_article()

    created = expect_ok(auth_api.create_article(data), ArticleInResponse, status=201).article

    assert created.title == data.title


@pytest.mark.operation("GET /api/articles/{slug}")
def test_get_article(api: ConduitApi, article: ArticleForResponse) -> None:
    fetched = expect_ok(api.get_article(article.slug), ArticleInResponse).article

    assert fetched.slug == article.slug


@pytest.mark.operation("PUT /api/articles/{slug}")
def test_update_article(auth_api: ConduitApi, article: ArticleForResponse) -> None:
    updated = expect_ok(auth_api.update_article(article.slug, body="Updated by the smoke test"), ArticleInResponse).article

    assert updated.body == "Updated by the smoke test"


@pytest.mark.operation("DELETE /api/articles/{slug}")
def test_delete_article(auth_api: ConduitApi, article: ArticleForResponse) -> None:
    expect_no_content(auth_api.delete_article(article.slug))


@pytest.mark.operation("POST /api/articles/{slug}/favorite")
def test_favorite(other_api: ConduitApi, article: ArticleForResponse) -> None:
    favorited = expect_ok(other_api.favorite(article.slug), ArticleInResponse).article

    assert favorited.favorited is True


@pytest.mark.operation("DELETE /api/articles/{slug}/favorite")
def test_unfavorite(other_api: ConduitApi, article: ArticleForResponse) -> None:
    expect_ok(other_api.favorite(article.slug), ArticleInResponse)

    unfavorited = expect_ok(other_api.unfavorite(article.slug), ArticleInResponse).article

    assert unfavorited.favorited is False
