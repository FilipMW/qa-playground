"""Smoke: comments. `comment` is written by `other_api`'s user on `article`."""
import pytest

from qa.api import ConduitApi
from qa.assertions import expect_no_content, expect_ok
from qa.models.conduit import ArticleForResponse, Comment, CommentInResponse, ListOfCommentsInResponse


@pytest.mark.operation("GET /api/articles/{slug}/comments")
def test_list_comments(api: ConduitApi, comment: Comment, article: ArticleForResponse) -> None:
    comments = expect_ok(api.list_comments(article.slug), ListOfCommentsInResponse).comments

    assert [c.id for c in comments] == [comment.id]


@pytest.mark.operation("POST /api/articles/{slug}/comments")
def test_add_comment(auth_api: ConduitApi, article: ArticleForResponse) -> None:
    added = expect_ok(auth_api.add_comment(article.slug, "Smoke"), CommentInResponse, status=201).comment

    assert added.body == "Smoke"


@pytest.mark.operation("DELETE /api/articles/{slug}/comments/{comment_id}")
def test_delete_comment(other_api: ConduitApi, comment: Comment, article: ArticleForResponse) -> None:
    expect_no_content(other_api.delete_comment(article.slug, comment.id))
