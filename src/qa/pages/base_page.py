from playwright.sync_api import Locator, Page


class BasePage:
    """Shared bits of every page."""

    def __init__(self, page: Page) -> None:
        self.page = page
        self.nav = page.locator("nav")
        self.errors = page.locator(".error-messages")  # the app's one error list, on every form

    def nav_link(self, name: str) -> Locator:
        # Not exact: the profile link also holds an avatar <img>, whose alt text joins the accessible name.
        return self.nav.get_by_role("link", name=name)
