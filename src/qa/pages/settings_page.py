from playwright.sync_api import Page

from qa.pages.base_page import BasePage


class SettingsPage(BasePage):
    def __init__(self, page: Page) -> None:
        super().__init__(page)
        self.heading = page.get_by_role("heading", name="Your Settings")
        self.logout_button = page.get_by_role("button", name="Or click here to logout.")

    def open(self) -> "SettingsPage":
        """Through the nav link, from a page that's already open. Not page.goto("/settings"): a direct load
        sends a logged-in user to the home page (a bug, see tests/component/ui/test_settings.py)."""
        self.nav_link("Settings").click()
        return self

    def logout(self) -> None:
        self.logout_button.click()
