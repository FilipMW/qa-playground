"""The response checks in qa.assertions, on responses built in memory: no server needed.

Every API test relies on these helpers, so each failure branch is checked here: a helper that
passed when it shouldn't would turn every negative test into one that can't fail.
"""
from typing import Any

import httpx
import pytest

from qa.assertions import expect_error, expect_no_content, expect_ok
from qa.models.conduit import TagsInList

REQUEST = httpx.Request("GET", "http://test/api/tags")


def response(status: int, **content: Any) -> httpx.Response:
    """A response to REQUEST: pass json=... or text=... like httpx.Response."""
    return httpx.Response(status, request=REQUEST, **content)


# --- expect_ok ----------------------------------------------------------------------


def test_expect_ok_returns_the_parsed_model() -> None:
    parsed = expect_ok(response(200, json={"tags": ["qa"]}), TagsInList)

    assert parsed == TagsInList(tags=["qa"])


def test_expect_ok_accepts_a_type_that_is_not_a_model() -> None:
    assert expect_ok(response(200, json=["a", "b"]), list[str]) == ["a", "b"]


def test_expect_ok_fails_on_another_status_and_shows_the_response() -> None:
    with pytest.raises(AssertionError, match=r"expected HTTP 201, got:\nGET /api/tags -> 200\n"):
        expect_ok(response(200, json={"tags": []}), TagsInList, status=201)


@pytest.mark.parametrize(
    "body",
    [
        pytest.param({"tags": ["qa"], "count": 1}, id="unknown-field"),
        pytest.param({"tags": "qa"}, id="wrong-type"),
        pytest.param({}, id="missing-field"),
    ],
)
def test_expect_ok_fails_when_the_body_does_not_match_the_model(body: dict[str, Any]) -> None:
    with pytest.raises(AssertionError, match="response does not match TagsInList"):
        expect_ok(response(200, json=body), TagsInList)


@pytest.mark.parametrize(
    ("status", "content"),
    [
        pytest.param(200, {"text": "<html>maintenance</html>"}, id="html"),
        pytest.param(204, {}, id="empty"),
    ],
)
def test_expect_ok_fails_on_a_body_that_is_not_json(status: int, content: dict[str, str]) -> None:
    with pytest.raises(AssertionError, match=rf"expected a JSON body:\nGET /api/tags -> {status}"):
        expect_ok(response(status, **content), TagsInList, status=status)


# --- expect_error -------------------------------------------------------------------


def test_expect_error_returns_the_errors() -> None:
    errors = expect_error(response(403, json={"errors": ["authentication required"]}), 403)

    assert errors == ["authentication required"]


def test_expect_error_finds_the_message_in_any_error() -> None:
    body = {"errors": ["first problem", "user with this email already exists"]}

    expect_error(response(400, json=body), 400, "email")


def test_expect_error_fails_when_no_error_mentions_the_message() -> None:
    with pytest.raises(AssertionError, match="no error mentions 'email'"):
        expect_error(response(400, json={"errors": ["username taken"]}), 400, "email")


def test_expect_error_fails_on_another_status_and_shows_the_response() -> None:
    with pytest.raises(AssertionError, match=r"expected HTTP 403, got:\nGET /api/tags -> 200\n"):
        expect_error(response(200, json={"tags": []}), 403)


@pytest.mark.parametrize(
    "body",
    [
        pytest.param({"detail": "Not Found"}, id="no-errors-key"),
        pytest.param({"errors": []}, id="empty-list"),
        pytest.param({"errors": {"body": ["invalid"]}}, id="spec-format-object"),
        pytest.param(["invalid"], id="list-body"),
    ],
)
def test_expect_error_fails_without_a_non_empty_errors_list(body: Any) -> None:
    with pytest.raises(AssertionError, match="expected a non-empty `errors` list"):
        expect_error(response(400, json=body), 400)


def test_expect_error_fails_on_a_body_that_is_not_json() -> None:
    with pytest.raises(AssertionError, match=r"expected a JSON body:\nGET /api/tags -> 403\n<html>"):
        expect_error(response(403, text="<html>Forbidden</html>"), 403)


# --- expect_no_content --------------------------------------------------------------


def test_expect_no_content_passes_on_an_empty_204() -> None:
    expect_no_content(response(204))


def test_expect_no_content_fails_on_another_status_and_shows_the_response() -> None:
    with pytest.raises(AssertionError, match=r"expected HTTP 204, got:\nGET /api/tags -> 200\n"):
        expect_no_content(response(200, json={"tags": []}))


def test_expect_no_content_fails_on_a_body() -> None:
    with pytest.raises(AssertionError, match=r"expected an empty body:\nGET /api/tags -> 204\nnot empty"):
        expect_no_content(response(204, text="not empty"))
