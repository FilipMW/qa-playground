"""Browser fixtures, on top of the base ones. Imported by the conftest.py of the UI folders only,
so API-only folders don't load anything browser-related.
"""
import json

import pytest
from playwright.sync_api import Page

from qa.api import UserAccount
from qa.pages import LoginPage


@pytest.fixture
def logged_in_page(page: Page, user: UserAccount) -> Page:
    """Logs in without the UI: the account is created through the API (the `user` fixture),
    and its token is put where the app keeps it before any page script runs. Much faster than
    typing into the login form in every test.

    The token is re-applied on every page load, so a logout doesn't survive the next goto() or
    reload(): don't use this fixture for logout tests.
    """
    if not user.token:
        raise ValueError(f"{user.username} has no token: register the account before logging in with it")
    page.add_init_script(f"window.localStorage.setItem('jwt', {json.dumps(user.token)});")
    return page


@pytest.fixture
def form_logged_in_page(page: Page, user: UserAccount) -> Page:
    """Logs `user` in through the login form, for logout tests: unlike logged_in_page, a logout
    then lasts, because nothing puts the token back."""
    login = LoginPage(page).open()
    login.login(user.email, user.password)
    login.nav_link(user.username).wait_for()
    return page
