"""The spec drift check in qa.assertions.spec, on small specs built in memory: no server needed.

The smoke stage trusts this check to stop a build whose models are out of date, so each kind of
drift is checked here, and so is the message that tells the reader what moved.
"""
import copy
from collections.abc import Callable
from typing import Any

import pytest

from qa.assertions import expect_same_spec
from qa.assertions.spec import operations

SPEC: dict[str, Any] = {
    "openapi": "3.1.0",
    "info": {"title": "Conduit", "version": "1.0"},
    "paths": {
        "/api/tags": {"get": {"responses": {"200": {}}}},
        "/api/articles/{slug}": {
            "parameters": [{"name": "slug", "in": "path"}],
            "get": {"responses": {"200": {}}},
            "delete": {"responses": {"204": {}}},
        },
    },
    "components": {"schemas": {"TagsInList": {"type": "object"}, "Article": {"type": "object"}}},
}


def changed(edit: Callable[[dict[str, Any]], object]) -> dict[str, Any]:
    """A copy of SPEC with `edit(spec)` applied."""
    spec = copy.deepcopy(SPEC)
    edit(spec)
    return spec


def test_operations_lists_each_method_of_each_path_and_skips_other_keys() -> None:
    assert sorted(operations(SPEC)) == ["DELETE /api/articles/{slug}", "GET /api/articles/{slug}", "GET /api/tags"]


def test_expect_same_spec_passes_on_an_equal_spec() -> None:
    expect_same_spec(copy.deepcopy(SPEC), SPEC)


@pytest.mark.parametrize(
    ("live", "message"),
    [
        pytest.param(
            changed(lambda s: s["paths"]["/api/tags"].update(post={"responses": {"201": {}}})),
            "operation added: POST /api/tags",
            id="operation-added",
        ),
        pytest.param(
            changed(lambda s: s["paths"].pop("/api/tags")),
            "operation removed: GET /api/tags",
            id="operation-removed",
        ),
        pytest.param(
            changed(lambda s: s["paths"]["/api/tags"]["get"]["responses"].update({"404": {}})),
            "operation changed: GET /api/tags",
            id="operation-changed",
        ),
        pytest.param(
            changed(lambda s: s["components"]["schemas"].update(Profile={"type": "object"})),
            "schema added: Profile",
            id="schema-added",
        ),
        pytest.param(
            changed(lambda s: s["components"]["schemas"].pop("Article")),
            "schema removed: Article",
            id="schema-removed",
        ),
        pytest.param(
            changed(lambda s: s["components"]["schemas"]["TagsInList"].update(required=["tags"])),
            "schema changed: TagsInList",
            id="schema-changed",
        ),
        pytest.param(
            changed(lambda s: s["info"].update(version="2.0")),
            "top-level key changed: info",
            id="other-key",
        ),
        pytest.param(
            changed(lambda s: s["paths"]["/api/articles/{slug}"]["parameters"].append({"name": "x"})),
            "top-level key changed: paths",
            id="path-parameters",
        ),
    ],
)
def test_expect_same_spec_names_what_changed(live: dict[str, Any], message: str) -> None:
    with pytest.raises(AssertionError, match="the running API does not match the committed spec") as failure:
        expect_same_spec(live, SPEC)

    assert message in str(failure.value)
    assert "codegen.py --fetch" in str(failure.value)


def test_expect_same_spec_lists_only_what_changed() -> None:
    live = changed(lambda s: s["paths"].pop("/api/tags"))

    with pytest.raises(AssertionError) as failure:
        expect_same_spec(live, SPEC)

    assert "Article" not in str(failure.value)
    assert "/api/articles" not in str(failure.value)
