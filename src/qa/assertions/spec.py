"""Spec drift: does the running API still match the OpenAPI spec the models were generated from?

The generated models are only as good as the committed spec. If the API changes and the spec
in schemas/ doesn't, tests check responses against an outdated contract. This check catches that
and names what moved, by operation and by schema, instead of printing a diff of two large dicts.
"""
from typing import Any

__all__ = ["expect_same_spec", "operations"]

# The keys of an OpenAPI path item that are operations; the rest (parameters, summary...) are not.
HTTP_METHODS = ("get", "put", "post", "delete", "options", "head", "patch", "trace")

FIX = "If the change is intended: uv run python scripts/codegen.py --fetch, then review and commit schemas/."


def operations(spec: dict[str, Any]) -> dict[str, Any]:
    """The spec's operations by name, e.g. "GET /api/articles/{slug}" -> its definition."""
    return {
        f"{method.upper()} {path}": item[method]
        for path, item in spec.get("paths", {}).items()
        for method in HTTP_METHODS
        if method in item
    }


def _schemas(spec: dict[str, Any]) -> dict[str, Any]:
    return spec.get("components", {}).get("schemas", {})


def _changes(kind: str, live: dict[str, Any], committed: dict[str, Any]) -> list[str]:
    lines = [f"{kind} added: {name}" for name in sorted(live.keys() - committed.keys())]
    lines += [f"{kind} removed: {name}" for name in sorted(committed.keys() - live.keys())]
    lines += [f"{kind} changed: {name}" for name in sorted(live.keys() & committed.keys()) if live[name] != committed[name]]
    return lines


def expect_same_spec(live: dict[str, Any], committed: dict[str, Any]) -> None:
    """Checks that the running API's spec equals the committed one. On a difference, lists the
    operations and schemas that were added, removed or changed."""
    __tracebackhide__ = True
    if live == committed:
        return
    lines = _changes("operation", operations(live), operations(committed))
    lines += _changes("schema", _schemas(live), _schemas(committed))
    if not lines:  # paths and schemas match; something else differs (info, servers, security...)
        keys = sorted(key for key in live.keys() | committed.keys() if live.get(key) != committed.get(key))
        lines = [f"top-level key changed: {key}" for key in keys]
    raise AssertionError("the running API does not match the committed spec:\n  " + "\n  ".join(lines) + f"\n{FIX}")
