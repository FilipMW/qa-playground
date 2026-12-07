"""E2E in the browser: a new user's first session.

TODO. Page objects live in src/qa/pages/: RegisterPage and SettingsPage exist; add an ArticlePage
for the comments, following LoginPage and EditorPage.
  1. sign up on /register: the nav shows the new username
  2. publish an article in the editor (EditorPage.publish_article returns the API response)
  3. on the article page, post a comment, then delete it
  4. in the settings (SettingsPage.open, through the nav link: a direct /settings load is broken),
     change the bio
  5. log out, log back in on /login: the bio is still the new one (check it through the API
     or the settings page: profile pages are broken, see tests/component/ui/test_profile.py)
"""
