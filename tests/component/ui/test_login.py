"""The login page.

TODO: the sign-up page (/register): a new user ends up logged in; a taken username shows an error.
"""
import pytest
from playwright.sync_api import Page, expect

from qa.api import UserAccount
from qa.pages import LoginPage


def test_user_can_log_in(page: Page, user: UserAccount) -> None:
    login = LoginPage(page).open()

    login.login(user.email, user.password)

    expect(login.nav_link(user.username)).to_be_visible()
    expect(page).to_have_url("/")


@pytest.mark.xfail(
    strict=True,
    reason="BUG: backend returns errors as a list, not the {field: [messages]} object from the spec. "
    "The frontend's ListErrors crashes on it and the login page goes blank.",
)
def test_wrong_password_shows_error(page: Page, user: UserAccount) -> None:
    login = LoginPage(page).open()

    login.login(user.email, "not-the-password")

    expect(login.errors).to_be_visible(timeout=3000)
    expect(page).to_have_url("/login")
