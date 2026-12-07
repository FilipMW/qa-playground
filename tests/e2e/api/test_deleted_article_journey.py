"""E2E: an author deletes an article a reader follows, favourited and commented on.

test_author_journey.py checks that the article itself is gone. This checks the reader's side: every
list the article was in through the reader's own actions.
"""
import pytest

from qa.api import ConduitApi, UserAccount
from qa.assertions import expect_error, expect_no_content, expect_ok
from qa.builders.conduit import new_article
from qa.models.conduit import ArticleInResponse, CommentInResponse, ListOfArticlesInResponse, ProfileInResponse


@pytest.mark.jira("RW-204")
def test_deleted_article_leaves_the_readers_feed_favourites_and_comments(
    auth_api: ConduitApi, user: UserAccount, other_api: ConduitApi
) -> None:
    reader = other_api
    assert reader.user is not None
    slug = expect_ok(auth_api.create_article(new_article()), ArticleInResponse, status=201).article.slug
    expect_ok(reader.follow(user.username), ProfileInResponse)
    expect_ok(reader.favorite(slug), ArticleInResponse)
    expect_ok(reader.add_comment(slug, "Saving this one"), CommentInResponse, status=201)
    # First the article is in both lists, so the empty lists after the delete mean something.
    assert [a.slug for a in expect_ok(reader.feed(), ListOfArticlesInResponse).articles] == [slug]
    favourites = expect_ok(reader.list_articles(favorited=reader.user.username), ListOfArticlesInResponse).articles
    assert [a.slug for a in favourites] == [slug]

    expect_no_content(auth_api.delete_article(slug))

    assert expect_ok(reader.feed(), ListOfArticlesInResponse).articles == []
    assert expect_ok(reader.list_articles(favorited=reader.user.username), ListOfArticlesInResponse).articles == []
    expect_error(reader.list_comments(slug), 404)
