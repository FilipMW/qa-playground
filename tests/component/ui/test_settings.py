"""The settings page, and logging out from it."""
import pytest
from playwright.sync_api import Page, expect

from qa.api import UserAccount
from qa.pages import SettingsPage


@pytest.mark.xfail(
    strict=True,
    reason="BUG: the app counts as logged out until GET /user answers, and the settings page sends a "
    "logged-out visitor to / before it does, so /settings only opens through the nav link.",
)
def test_settings_page_opens_by_url(logged_in_page: Page) -> None:
    logged_in_page.goto("/settings")

    expect(SettingsPage(logged_in_page).heading).to_be_visible(timeout=3000)


@pytest.mark.jira("RW-102")
def test_logging_out_brings_back_the_logged_out_navigation(form_logged_in_page: Page, user: UserAccount) -> None:
    settings = SettingsPage(form_logged_in_page).open()

    settings.logout()

    expect(settings.nav_link("Sign in")).to_be_visible()
    expect(settings.nav_link(user.username)).not_to_be_attached()
