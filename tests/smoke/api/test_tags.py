"""Smoke: tags. The test publishes an article with a tag of its own first: on an empty database the
list would be empty, and an empty list matches the model without checking a single tag."""
import pytest

from qa.api import ConduitApi
from qa.assertions import expect_ok
from qa.builders.conduit import new_article, new_tag
from qa.models.conduit import ArticleInResponse, TagsInList


@pytest.mark.operation("GET /api/tags")
def test_tags(api: ConduitApi, auth_api: ConduitApi) -> None:
    tag = new_tag()
    expect_ok(auth_api.create_article(new_article(tags=[tag])), ArticleInResponse, status=201)

    tags = expect_ok(api.tags(), TagsInList).tags

    assert tag in tags
