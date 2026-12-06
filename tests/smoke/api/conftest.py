"""Smoke checks of the API contract: the spec itself, and one call per operation in it.

Opts in to the article fixtures (article, comment) like tests/component/api does; pytest finds
fixtures by name, so the import looks unused.
"""
import json
from pathlib import Path
from typing import Any

import pytest

from qa.fixtures.articles import article, comment  # noqa: F401

SPEC_FILE = Path("schemas") / "conduit.openapi.json"


@pytest.fixture(scope="session")
def committed_spec(pytestconfig: pytest.Config) -> dict[str, Any]:
    """The spec in schemas/, the one the models in qa.models were generated from."""
    spec: dict[str, Any] = json.loads((pytestconfig.rootpath / SPEC_FILE).read_text(encoding="utf-8"))
    return spec
