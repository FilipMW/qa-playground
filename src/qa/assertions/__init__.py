"""Response checks: custom `expect` matchers, written as functions.

    article = expect_ok(api.get_article(slug), ArticleInResponse).article   # status + schema -> typed object
    created = expect_ok(api.create_article(data), ArticleInResponse, status=201)
    expect_error(other_api.delete_article(slug), 403, "not an author")
    expect_no_content(auth_api.delete_article(slug))                         # 204, empty body
    expect_same_spec(live_spec, committed_spec)                              # see spec.py

Validating against the generated model checks the whole body against the spec. Unknown fields
fail too (the models use extra="forbid"), so API drift is caught by every test that uses expect_ok.
"""
from typing import Any

import httpx
from pydantic import TypeAdapter, ValidationError

from qa.assertions.spec import expect_same_spec

__all__ = ["expect_error", "expect_no_content", "expect_ok", "expect_same_spec"]


def _describe(response: httpx.Response) -> str:
    return f"{response.request.method} {response.request.url.path} -> {response.status_code}\n{response.text[:1000]}"


def _json_body(response: httpx.Response) -> Any:
    """The parsed body; a body that isn't JSON fails like any other check, with the response shown."""
    __tracebackhide__ = True
    try:
        return response.json()
    except ValueError:  # JSONDecodeError, or a body that isn't valid text
        raise AssertionError(f"expected a JSON body:\n{_describe(response)}") from None


def expect_ok[T](response: httpx.Response, model: type[T] | Any, *, status: int = 200) -> T:
    """Checks the status code, validates the body against `model` and returns the parsed object.

    `model` can be a model class or a type like list[Comment].
    """
    __tracebackhide__ = True  # pytest: point the failure at the test, not at this helper
    if response.status_code != status:
        raise AssertionError(f"expected HTTP {status}, got:\n{_describe(response)}")
    body = _json_body(response)
    try:
        return TypeAdapter(model).validate_python(body)
    except ValidationError as exc:
        name = getattr(model, "__name__", str(model))
        raise AssertionError(f"response does not match {name}:\n{exc}\n\n{_describe(response)}") from None


def expect_error(response: httpx.Response, status: int, message: str | None = None) -> list[Any]:
    """Checks an error response: the status code, an `errors` list, and optionally that one of
    the errors contains `message`. Returns the errors.

    This backend sends {"errors": ["..."]}, and for validation errors (422) a list of
    {"loc", "msg", "type"} objects. The spec's {"errors": {"body": [...]}} is a known bug,
    see test_login_error_body_follows_spec.
    """
    __tracebackhide__ = True
    if response.status_code != status:
        raise AssertionError(f"expected HTTP {status}, got:\n{_describe(response)}")
    body = _json_body(response)
    errors = body.get("errors") if isinstance(body, dict) else None
    if not isinstance(errors, list) or not errors:
        raise AssertionError(f"expected a non-empty `errors` list:\n{_describe(response)}")
    if message is not None and not any(message in str(error) for error in errors):
        raise AssertionError(f"no error mentions {message!r}:\n{_describe(response)}")
    return errors


def expect_no_content(response: httpx.Response, *, status: int = 204) -> None:
    """Checks a response that must have no body, such as a successful DELETE."""
    __tracebackhide__ = True
    if response.status_code != status:
        raise AssertionError(f"expected HTTP {status}, got:\n{_describe(response)}")
    if response.content:
        raise AssertionError(f"expected an empty body:\n{_describe(response)}")
