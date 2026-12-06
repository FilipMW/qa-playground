"""Library stage: tests of the testing library in src/qa, not of the app. The app's own unit tests
belong to its developers, in its repository. These check the helpers every other test relies on
(an assertion that can't fail would make every test that uses it pass), on data built in memory,
so no app needs to run.
"""
