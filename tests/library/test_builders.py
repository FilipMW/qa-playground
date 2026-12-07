"""The test data builders (qa/builders/conduit.py). Tests run in parallel against one database, so
the builders must never repeat a value the API keeps unique.

Random data rarely repeats on its own, so these tests force the case that would repeat: the same
random draw again, or a list of two words to pick from.
"""
import re
from collections.abc import Callable, Iterator

import pytest
from faker.providers.lorem import Provider as LoremProvider

from qa.builders.conduit import PASSWORD, fake, new_article, new_tag, new_user

USERNAME = re.compile(r"qa_[a-z0-9]{8}")


@pytest.fixture
def reseeded() -> Iterator[None]:
    """For a test that seeds the shared Faker: random again afterwards, for the tests after it."""
    yield
    fake.seed_instance()


def test_a_new_user_has_a_matching_email_and_the_shared_password() -> None:
    user = new_user()

    assert USERNAME.fullmatch(user.username)
    assert user.email == f"{user.username}@example.com"
    assert user.password == PASSWORD


@pytest.mark.usefixtures("reseeded")
@pytest.mark.parametrize(
    "build",
    [
        pytest.param(lambda: new_user().username, id="username"),
        pytest.param(new_tag, id="tag"),
        pytest.param(lambda: new_article().title, id="title"),
    ],
)
def test_the_same_random_draw_still_gives_a_new_value(build: Callable[[], str]) -> None:
    # Same seed, same draw: only Faker's `unique` makes the second value differ.
    fake.seed_instance(1)
    first = build()
    fake.seed_instance(1)

    assert build() != first


def test_an_empty_tag_list_stays_empty() -> None:
    assert new_article(tags=[]).tag_list == []


def test_default_tags_are_two_different_words(monkeypatch: pytest.MonkeyPatch) -> None:
    # With two words to pick from, picking them one at a time would repeat one in half the articles.
    lorem = next(provider for provider in fake.providers if isinstance(provider, LoremProvider))
    monkeypatch.setattr(lorem, "word_list", ("alpha", "beta"))

    tag_lists = [new_article().tag_list for _ in range(100)]

    assert [tags for tags in tag_lists if sorted(tags or []) != ["alpha", "beta"]] == []
