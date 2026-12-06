"""Articles: create, read, filter, edit, delete. Comments, favourites and the feed have their own modules.

The `article` fixture (qa/fixtures/articles.py) publishes one as `user` and deletes it afterwards.

TODO:
  - creating an article without a title gives 422; parametrize over title / description / body
  - a slug that doesn't exist gives 404, for GET, PUT and DELETE (parametrize over the method)
  - someone else can't delete the article either (403), like the edit test below
  - filter by tag: ?tag= returns the new article (give it a unique tag, so other tests' data can't interfere)
"""
import pytest

from qa.api import ConduitApi, UserAccount
from qa.assertions import expect_error, expect_ok
from qa.builders.conduit import new_article
from qa.models.conduit import ArticleForResponse, ArticleInResponse, ListOfArticlesInResponse


@pytest.mark.jira("RW-201")
def test_create_article(auth_api: ConduitApi, user: UserAccount) -> None:
    data = new_article(tags=["pytest", "qa"])

    created = expect_ok(auth_api.create_article(data), ArticleInResponse, status=201).article

    assert created.title == data.title
    assert created.author.username == user.username
    assert sorted(created.tag_list) == ["pytest", "qa"]


def test_anonymous_user_cannot_create_article(api: ConduitApi) -> None:
    expect_error(api.create_article(new_article()), 403)


@pytest.mark.jira("RW-202")
def test_get_article_by_slug(api: ConduitApi, article: ArticleForResponse) -> None:
    fetched = expect_ok(api.get_article(article.slug), ArticleInResponse).article

    assert fetched.title == article.title


@pytest.mark.jira("RW-202")
def test_filter_articles_by_author(api: ConduitApi, user: UserAccount, article: ArticleForResponse) -> None:
    listed = expect_ok(api.list_articles(author=user.username), ListOfArticlesInResponse).articles

    assert [a.slug for a in listed] == [article.slug]


@pytest.mark.jira("RW-203")
def test_only_the_author_can_edit(other_api: ConduitApi, auth_api: ConduitApi, article: ArticleForResponse) -> None:
    expect_error(other_api.update_article(article.slug, body="Rewritten by someone else"), 403, "not an author")

    unchanged = expect_ok(auth_api.get_article(article.slug), ArticleInResponse).article
    assert unchanged.body == article.body


@pytest.mark.jira("RW-204")
def test_deleted_article_is_gone(auth_api: ConduitApi, article: ArticleForResponse) -> None:
    assert auth_api.delete_article(article.slug).status_code == 204
    expect_error(auth_api.get_article(article.slug), 404)


@pytest.mark.xfail(
    strict=True,
    reason="BUG: articlesCount is the number of articles in the returned page, not the total "
    "the spec requires for pagination (limit=1 gives articlesCount=1). Found by the load test.",
)
def test_articles_count_is_total_not_page_size(auth_api: ConduitApi, user: UserAccount) -> None:
    for _ in range(2):
        expect_ok(auth_api.create_article(new_article()), ArticleInResponse, status=201)

    page = expect_ok(auth_api.list_articles(author=user.username, limit=1), ListOfArticlesInResponse)

    assert len(page.articles) == 1
    assert page.articles_count == 2
