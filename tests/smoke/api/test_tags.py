"""Smoke: tags."""
import pytest

from qa.api import ConduitApi
from qa.assertions import expect_ok
from qa.models.conduit import TagsInList


@pytest.mark.operation("GET /api/tags")
def test_tags(api: ConduitApi) -> None:
    expect_ok(api.tags(), TagsInList)
