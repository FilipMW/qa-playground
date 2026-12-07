"""The article editor."""
import pytest
from playwright.sync_api import Page, Route, expect

from qa.builders.conduit import new_article
from qa.pages import EditorPage


def test_published_article_page_shows_content(logged_in_page: Page) -> None:
    """Publishing through the editor, then opening the article page.

    The page is opened by the slug from the API response, not found through the global feed:
    the feed is sorted oldest-first (a known bug, see test_global_feed_is_newest_first), so a
    new article lands on page 1 only while the database is nearly empty. A test that depends on
    how much data happens to exist passes on a fresh database and fails on a used one.
    """
    page = logged_in_page
    article = new_article(tags=["playwright"])

    created = EditorPage(page).open().publish_article(article)
    page.goto(f"/article/{created.slug}")

    expect(page.get_by_role("heading", level=1)).to_have_text(article.title)
    expect(page.get_by_text(article.body)).to_be_visible()
    expect(page.get_by_text("playwright", exact=True)).to_be_visible()


def reject_missing_title(route: Route) -> None:
    """Rejects the create request in the RealWorld spec's error format ({field: [messages]}), the one the
    frontend reads. The committed spec (schemas/conduit.openapi.json) has a list instead: the backend's bug."""
    if route.request.method != "POST":
        route.fallback()
        return
    route.fulfill(status=422, json={"errors": {"title": ["can't be blank"]}})


@pytest.mark.xfail(
    strict=True,
    reason="BUG: the editor goes to / as soon as Publish is clicked, without waiting for the API, "
    "so a rejected article disappears without a message.",
)
def test_publishing_without_a_title_keeps_the_editor_open_with_an_error(logged_in_page: Page) -> None:
    """The rejection is stubbed. The real backend accepts an empty title and saves the article under an
    empty slug, which can't be opened or deleted (see the empty-slug bug in tests/component/api), so the
    test would leave data behind that breaks later runs. The stub checks only what the editor does."""
    page = logged_in_page
    page.route("**/api/articles", reject_missing_title)
    article = new_article()
    editor = EditorPage(page).open()

    editor.description.fill(article.description)
    editor.body.fill(article.body)
    editor.publish.click()

    expect(editor.errors).to_contain_text("title can't be blank", timeout=3000)
    expect(page).to_have_url("/editor")
