"""E2E worked example: an author's whole path, from sign-up to deleting the article.

A component test checks one endpoint. Here every step uses what the step before returned
(token -> slug -> comment), and each check is about the state the earlier steps built up, as
seen by a *different* user where that matters. The chained load-test journeys in perf/locustfiles/
work the same way.
"""
from collections.abc import Callable

import pytest

from qa.api import ConduitApi
from qa.assertions import expect_error, expect_ok
from qa.builders.conduit import new_article, new_user
from qa.models.conduit import (
    ArticleInResponse,
    CommentInResponse,
    ListOfArticlesInResponse,
    ListOfCommentsInResponse,
    UserInResponse,
)
from qa.utils.config import Settings


@pytest.mark.jira("RW-901")
def test_author_publishes_edits_gets_feedback_and_deletes(
    api: ConduitApi, settings: Settings, api_factory: Callable[[], ConduitApi]
) -> None:
    # 1. Sign up and log in with the new account (the login token is the one the client uses).
    account = new_user()
    expect_ok(api.register(account), UserInResponse, status=201)
    token = expect_ok(api.login(account.email, account.password), UserInResponse).user.token
    with ConduitApi(settings.conduit_url, token=token, timeout=settings.http_timeout) as author:
        # 2. Publish.
        draft = new_article(tags=["e2e"])
        slug = expect_ok(author.create_article(draft), ArticleInResponse, status=201).article.slug

        # 3. Edit the title: the slug follows the title, so the old one stops working.
        new_title = f"{draft.title} (updated)"
        edited = expect_ok(author.update_article(slug, title=new_title), ArticleInResponse).article
        old_slug, slug = slug, edited.slug
        assert slug != old_slug
        expect_error(api.get_article(old_slug), 404)

        # 4. A reader finds it by the author's name, favourites it and comments.
        reader = api_factory()
        listed = expect_ok(reader.list_articles(author=account.username), ListOfArticlesInResponse).articles
        assert [a.title for a in listed] == [new_title]
        expect_ok(reader.favorite(slug), ArticleInResponse)
        expect_ok(reader.add_comment(slug, "Thanks, this helped!"), CommentInResponse, status=201)

        # 5. The author sees the feedback.
        article = expect_ok(author.get_article(slug), ArticleInResponse).article
        assert (article.favorites_count, article.favorited) == (1, False)  # `favorited` is per viewer
        comments = expect_ok(author.list_comments(slug), ListOfCommentsInResponse).comments
        assert [(c.body, c.author.username) for c in comments] == [("Thanks, this helped!", reader.user.username)]

        # 6. Delete: the article and its comments are gone for everyone.
        assert author.delete_article(slug).status_code == 204
        expect_error(reader.get_article(slug), 404)
        expect_error(reader.list_comments(slug), 404)
        assert expect_ok(reader.list_articles(author=account.username), ListOfArticlesInResponse).articles == []
