"""Test data for the RealWorld (Conduit) API. Every call returns unique data, so tests never
collide, even when they run in parallel against the same database.

    account = new_user()                 # register it with ConduitApi.register(account)
    article = new_article(tags=["qa"])   # publish it with ConduitApi.create_article(article)
"""
from faker import Faker

from qa.api.conduit import UserAccount
from qa.models.conduit import ArticleInCreate

fake = Faker()
PASSWORD = "Passw0rd!"

# For "not found" tests: values no test data can have. Titles end in a number, and so do their slugs;
# usernames are qa_ plus 8 letters and digits.
UNKNOWN_SLUG = "no-such-article"
UNKNOWN_USERNAME = "qa_nobody"
UNKNOWN_ID = 2**31 - 1  # the largest Postgres integer, so no row can have it as its id


def new_user() -> UserAccount:
    suffix = fake.unique.bothify("??##??##").lower()
    return UserAccount(username=f"qa_{suffix}", email=f"qa_{suffix}@example.com", password=PASSWORD)


def new_tag() -> str:
    """A tag no other article has, so a check for it can't pass on someone else's data."""
    return f"tag{fake.unique.random_int(1, 10**9)}"


def new_article(tags: list[str] | None = None) -> ArticleInCreate:
    return ArticleInCreate(
        title=f"{fake.sentence(nb_words=4).rstrip('.')} {fake.unique.random_int(1, 10**9)}",
        description=fake.sentence(),
        body=fake.paragraph(nb_sentences=5),
        # The alias, not tag_list: pydantic takes both (populate_by_name), but type checkers only know the alias.
        tagList=tags if tags is not None else fake.words(nb=2, unique=True),  # different words: the API drops a repeated tag
    )
