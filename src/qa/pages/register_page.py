from playwright.sync_api import Page

from qa.api.conduit import UserAccount
from qa.pages.base_page import BasePage


class RegisterPage(BasePage):
    def __init__(self, page: Page) -> None:
        super().__init__(page)
        self.username = page.get_by_placeholder("Username")
        self.email = page.get_by_placeholder("Email")
        self.password = page.get_by_placeholder("Password")
        self.submit = page.get_by_role("button", name="Sign up")

    def open(self) -> "RegisterPage":
        self.page.goto("/register")
        return self

    def sign_up(self, account: UserAccount) -> None:
        self.username.fill(account.username)
        self.email.fill(account.email)
        self.password.fill(account.password)
        self.submit.click()
