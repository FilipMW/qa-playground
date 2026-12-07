"""Pages that need a logged-in user, opened by a logged-out visitor."""
import pytest
from playwright.sync_api import Page, expect


@pytest.mark.parametrize(
    "path",
    [
        "/settings",
        pytest.param(
            "/editor",
            marks=pytest.mark.xfail(
                strict=True,
                reason="BUG: the editor has no login check, unlike the settings page: a logged-out visitor gets "
                "the form, and Publish then fails without a message.",
            ),
        ),
    ],
)
def test_logged_out_visitor_is_sent_away(page: Page, path: str) -> None:
    page.goto(path)

    expect(page).not_to_have_url(path, timeout=3000)
