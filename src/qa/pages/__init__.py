"""Page objects for the RealWorld UI. Shared by the component and e2e UI tests.

    from qa.pages import EditorPage, LoginPage
"""
from qa.pages.base_page import BasePage
from qa.pages.editor_page import EditorPage
from qa.pages.login_page import LoginPage
from qa.pages.register_page import RegisterPage
from qa.pages.settings_page import SettingsPage

__all__ = ["BasePage", "EditorPage", "LoginPage", "RegisterPage", "SettingsPage"]
