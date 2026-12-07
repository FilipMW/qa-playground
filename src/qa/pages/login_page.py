from playwright.sync_api import Page

from qa.pages.base_page import BasePage


class LoginPage(BasePage):
    def __init__(self, page: Page) -> None:
        super().__init__(page)
        self.email = page.get_by_placeholder("Email")
        self.password = page.get_by_placeholder("Password")
        self.submit = page.get_by_role("button", name="Sign in")

    def open(self) -> "LoginPage":
        self.page.goto("/login")  # relative to --base-url / base_url in pyproject.toml
        return self

    def login(self, email: str, password: str) -> None:
        self.email.fill(email)
        self.password.fill(password)
        self.submit.click()
