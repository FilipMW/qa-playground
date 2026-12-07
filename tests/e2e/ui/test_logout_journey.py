"""E2E in the browser: after logging out, nothing brings the logged-in session back."""
import pytest
from playwright.sync_api import Page, expect

from qa.api import UserAccount
from qa.pages import SettingsPage


@pytest.mark.jira("RW-102")
def test_reload_and_back_after_logout_stay_logged_out(form_logged_in_page: Page, user: UserAccount) -> None:
    page = form_logged_in_page
    settings = SettingsPage(page).open()
    expect(settings.heading).to_be_visible()

    settings.logout()
    expect(settings.nav_link("Sign in")).to_be_visible()

    page.reload()
    expect(settings.nav_link("Sign in")).to_be_visible()
    page.go_back()  # to /settings, which sends a logged-out visitor on to /
    expect(page).to_have_url("/")
    expect(settings.nav_link("Sign in")).to_be_visible()
    expect(settings.nav_link(user.username)).not_to_be_attached()
