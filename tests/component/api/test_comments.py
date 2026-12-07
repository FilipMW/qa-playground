"""Comments on an article. The `comment` fixture is a comment by `other_api`'s user on `article`."""
import pytest

from qa.api import ConduitApi
from qa.assertions import expect_error, expect_no_content, expect_ok
from qa.builders.conduit import UNKNOWN_ID, UNKNOWN_SLUG
from qa.models.conduit import ArticleForResponse, Comment, CommentInResponse, ListOfCommentsInResponse


@pytest.mark.jira("RW-301")
def test_add_and_list_comments(auth_api: ConduitApi, article: ArticleForResponse) -> None:
    expect_ok(auth_api.add_comment(article.slug, "First!"), CommentInResponse, status=201)

    comments = expect_ok(auth_api.list_comments(article.slug), ListOfCommentsInResponse).comments

    assert [c.body for c in comments] == ["First!"]


@pytest.mark.jira("RW-302")
def test_cannot_delete_someone_elses_comment(auth_api: ConduitApi, article: ArticleForResponse, comment: Comment) -> None:
    # Even the article's author can't delete a reader's comment.
    expect_error(auth_api.delete_comment(article.slug, comment.id), 403)

    comments = expect_ok(auth_api.list_comments(article.slug), ListOfCommentsInResponse).comments
    assert [c.id for c in comments] == [comment.id]


@pytest.mark.jira("RW-301")
def test_anyone_can_read_comments(api: ConduitApi, article: ArticleForResponse, comment: Comment) -> None:
    comments = expect_ok(api.list_comments(article.slug), ListOfCommentsInResponse).comments

    assert [c.id for c in comments] == [comment.id]


def test_anonymous_user_cannot_comment(api: ConduitApi, article: ArticleForResponse) -> None:
    expect_error(api.add_comment(article.slug, "Hello"), 403, "authentication required")


@pytest.mark.jira("RW-301")
def test_commenting_on_an_unknown_article_gives_404(auth_api: ConduitApi) -> None:
    expect_error(auth_api.add_comment(UNKNOWN_SLUG, "Hello"), 404, "article does not exist")


@pytest.mark.jira("RW-302")
def test_author_of_a_comment_can_delete_it(other_api: ConduitApi, article: ArticleForResponse, comment: Comment) -> None:
    expect_no_content(other_api.delete_comment(article.slug, comment.id))

    assert expect_ok(other_api.list_comments(article.slug), ListOfCommentsInResponse).comments == []


@pytest.mark.jira("RW-302")
def test_deleting_an_unknown_comment_gives_404(auth_api: ConduitApi, article: ArticleForResponse) -> None:
    expect_error(auth_api.delete_comment(article.slug, UNKNOWN_ID), 404, "comment does not exist")
