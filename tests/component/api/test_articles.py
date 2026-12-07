"""Articles: create, read, filter, edit, delete. Comments, favourites and the feed have their own modules.

The `article` fixture (qa/fixtures/articles.py) publishes one as `user` and deletes it afterwards.

The slug is made from the title alone, so two articles can't share a title, whoever writes them.
"""
from collections.abc import Callable

import httpx
import pytest

from qa.api import ConduitApi, UserAccount
from qa.assertions import expect_error, expect_ok
from qa.builders.conduit import UNKNOWN_SLUG, new_article, new_tag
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


@pytest.mark.jira("RW-201")
@pytest.mark.parametrize("missing", ["title", "description", "body"])
def test_create_without_a_required_field_gives_422(auth_api: ConduitApi, missing: str) -> None:
    fields = new_article().model_dump(by_alias=True)
    del fields[missing]

    errors = expect_error(auth_api.request("POST", "/articles", json={"article": fields}), 422)

    assert [error["loc"][-1] for error in errors] == [missing]


@pytest.mark.jira("RW-201")
@pytest.mark.parametrize(
    "same_slug",
    [
        pytest.param(lambda title: title, id="same title"),
        pytest.param(lambda title: f"{title.upper()}!", id="other case and punctuation"),
    ],
)
def test_a_title_that_gives_a_taken_slug_is_rejected(
    other_api: ConduitApi, article: ArticleForResponse, same_slug: Callable[[str], str]
) -> None:
    # Another user, so the rule is about the slug, not about one author repeating themselves.
    duplicate = new_article().model_copy(update={"title": same_slug(article.title)})

    expect_error(other_api.create_article(duplicate), 400, "already exists")


@pytest.mark.jira("RW-202")
def test_get_article_by_slug(api: ConduitApi, article: ArticleForResponse) -> None:
    fetched = expect_ok(api.get_article(article.slug), ArticleInResponse).article

    assert fetched.title == article.title


@pytest.mark.jira("RW-202")
def test_filter_articles_by_author(api: ConduitApi, user: UserAccount, article: ArticleForResponse) -> None:
    listed = expect_ok(api.list_articles(author=user.username), ListOfArticlesInResponse).articles

    assert [a.slug for a in listed] == [article.slug]


@pytest.mark.jira("RW-202")
def test_filter_articles_by_tag(api: ConduitApi, auth_api: ConduitApi) -> None:
    tag = new_tag()
    tagged = expect_ok(auth_api.create_article(new_article(tags=[tag])), ArticleInResponse, status=201).article

    listed = expect_ok(api.list_articles(tag=tag), ListOfArticlesInResponse).articles

    assert [a.slug for a in listed] == [tagged.slug]


@pytest.mark.jira("RW-202")
def test_offset_skips_articles_and_limit_caps_the_page(api: ConduitApi, auth_api: ConduitApi, user: UserAccount) -> None:
    for _ in range(3):
        expect_ok(auth_api.create_article(new_article()), ArticleInResponse, status=201)

    page = expect_ok(api.list_articles(author=user.username, limit=2, offset=2), ListOfArticlesInResponse)

    # Only the count: which article is left over depends on the order, which is a bug (test_feed.py).
    assert len(page.articles) == 1


@pytest.mark.jira("RW-202")
@pytest.mark.parametrize(
    ("params", "invalid"),
    [
        pytest.param({"limit": 0}, "limit", id="limit=0"),
        pytest.param({"offset": -1}, "offset", id="offset=-1"),
        pytest.param({"limit": "ten"}, "limit", id="limit not a number"),
    ],
)
def test_an_invalid_page_gives_422(api: ConduitApi, params: dict[str, object], invalid: str) -> None:
    errors = expect_error(api.request("GET", "/articles", params=params), 422)

    assert [error["loc"] for error in errors] == [["query", invalid]]


@pytest.mark.jira("RW-203")
def test_only_the_author_can_edit(other_api: ConduitApi, auth_api: ConduitApi, article: ArticleForResponse) -> None:
    expect_error(other_api.update_article(article.slug, body="Rewritten by someone else"), 403, "not an author")

    unchanged = expect_ok(auth_api.get_article(article.slug), ArticleInResponse).article
    assert unchanged.body == article.body


@pytest.mark.jira("RW-203")
def test_a_new_title_moves_the_article_to_a_new_slug(
    api: ConduitApi, auth_api: ConduitApi, article: ArticleForResponse, request: pytest.FixtureRequest
) -> None:
    title = new_article().title

    renamed = expect_ok(auth_api.update_article(article.slug, title=title), ArticleInResponse).article
    # The `article` fixture deletes by the old slug, which is gone: delete by the new one, even if an assert fails.
    request.addfinalizer(lambda: auth_api.delete_article(renamed.slug))

    assert renamed.slug != article.slug
    assert expect_ok(api.get_article(renamed.slug), ArticleInResponse).article.title == title
    expect_error(api.get_article(article.slug), 404)


@pytest.mark.jira("RW-204")
def test_deleted_article_is_gone(auth_api: ConduitApi, article: ArticleForResponse) -> None:
    assert auth_api.delete_article(article.slug).status_code == 204
    expect_error(auth_api.get_article(article.slug), 404)


@pytest.mark.jira("RW-204")
def test_only_the_author_can_delete(other_api: ConduitApi, api: ConduitApi, article: ArticleForResponse) -> None:
    expect_error(other_api.delete_article(article.slug), 403, "not an author")

    expect_ok(api.get_article(article.slug), ArticleInResponse)


@pytest.mark.parametrize(
    "call",
    [
        pytest.param(lambda api, slug: api.get_article(slug), id="GET", marks=pytest.mark.jira("RW-202")),
        pytest.param(lambda api, slug: api.update_article(slug, body="New body"), id="PUT", marks=pytest.mark.jira("RW-203")),
        pytest.param(lambda api, slug: api.delete_article(slug), id="DELETE", marks=pytest.mark.jira("RW-204")),
    ],
)
def test_an_unknown_slug_gives_404(auth_api: ConduitApi, call: Callable[[ConduitApi, str], httpx.Response]) -> None:
    expect_error(call(auth_api, UNKNOWN_SLUG), 404, "article does not exist")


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


@pytest.mark.xfail(
    strict=True,
    reason="BUG: renaming an article to another article's title gives 500. Create checks that the slug "
    "is free (400 'article already exists'), update doesn't, and the database's unique index on the "
    "slug raises instead.",
)
def test_renaming_to_a_taken_title_is_rejected(auth_api: ConduitApi) -> None:
    first = expect_ok(auth_api.create_article(new_article()), ArticleInResponse, status=201).article
    second = expect_ok(auth_api.create_article(new_article()), ArticleInResponse, status=201).article

    expect_error(auth_api.update_article(second.slug, title=first.title), 400, "already exists")


@pytest.mark.xfail(
    strict=True,
    reason="BUG: a title with no letters or digits ('!!!', an emoji) gets the empty slug, so the article "
    "can't be opened, edited or deleted, and from then on every such title is rejected as 'article "
    "already exists'. The spec doesn't say what to do with such a title, so either fix passes: "
    "rejecting it, or giving the article a slug that isn't empty.",
)
def test_a_title_without_letters_is_rejected_or_gets_a_slug(auth_api: ConduitApi) -> None:
    data = new_article().model_copy(update={"title": "!!!"})

    body = auth_api.create_article(data).json()

    # The two ways the bug shows: the first such article on a database, and every one after it.
    assert body.get("article", {}).get("slug") != "", "created with an empty slug"
    assert "article already exists" not in body.get("errors", []), "rejected as a duplicate of an earlier empty slug"
