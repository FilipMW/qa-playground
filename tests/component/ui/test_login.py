"""The login and sign-up pages."""
from dataclasses import replace

import pytest
from playwright.sync_api import Page, expect

from qa.api import UserAccount
from qa.builders.conduit import new_user
from qa.pages import LoginPage, RegisterPage

ERROR_LIST_BUG = (
    "BUG: backend returns errors as a list, not the {field: [messages]} object from the spec. "
    "The frontend's ListErrors crashes on it and the page goes blank."
)


def test_user_can_log_in(page: Page, user: UserAccount) -> None:
    login = LoginPage(page).open()

    login.login(user.email, user.password)

    expect(login.nav_link(user.username)).to_be_visible()
    expect(page).to_have_url("/")


@pytest.mark.xfail(strict=True, reason=ERROR_LIST_BUG)
def test_wrong_password_shows_error(page: Page, user: UserAccount) -> None:
    login = LoginPage(page).open()

    login.login(user.email, "not-the-password")

    expect(login.errors).to_be_visible(timeout=3000)
    expect(page).to_have_url("/login")


@pytest.mark.jira("RW-101")
def test_new_user_is_logged_in_after_signing_up(page: Page) -> None:
    account = new_user()
    register = RegisterPage(page).open()

    register.sign_up(account)

    expect(register.nav_link(account.username)).to_be_visible()


@pytest.mark.xfail(
    strict=True,
    reason="BUG: after signing up the app goes to /login, so a logged-in user sees the sign-in form. "
    "Its own redirect after sign-up is / (reducers/common.js), as after a login, but App.js no longer follows it.",
)
def test_signing_up_lands_on_the_home_page(page: Page) -> None:
    account = new_user()
    register = RegisterPage(page).open()

    register.sign_up(account)

    expect(register.nav_link(account.username)).to_be_visible()
    expect(page).to_have_url("/", timeout=3000)


@pytest.mark.xfail(strict=True, reason=ERROR_LIST_BUG)
def test_signing_up_with_a_taken_username_shows_error(page: Page, user: UserAccount) -> None:
    register = RegisterPage(page).open()

    register.sign_up(replace(new_user(), username=user.username))

    expect(register.errors).to_be_visible(timeout=3000)
    expect(page).to_have_url("/register")
