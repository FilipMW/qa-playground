"""Every operation in the spec has a smoke test, and every smoke test names a real operation.

Each contract test in this folder is marked with the operation it calls:

    @pytest.mark.operation("GET /api/tags")

The markers are read from the test modules themselves, not from the collected tests, so the check
gives the same answer for `pytest tests/smoke/api` and for a run of this file alone. When the spec
gains an endpoint (after `codegen.py --fetch`), the smoke stage fails until someone adds its test.
"""
import importlib
import pkgutil
from collections import defaultdict
from typing import Any

from qa.assertions.spec import operations


def marked_operations() -> dict[str, list[str]]:
    """Operation -> the tests marked with it, from every test module in this package."""
    found: defaultdict[str, list[str]] = defaultdict(list)
    package = importlib.import_module(__package__)
    for module_info in pkgutil.iter_modules(package.__path__):
        if not module_info.name.startswith("test_"):
            continue
        module = importlib.import_module(f"{__package__}.{module_info.name}")
        tests = {name: test for name, test in vars(module).items() if name.startswith("test_")}
        for name, test in tests.items():
            for mark in getattr(test, "pytestmark", []):  # where @pytest.mark.<name> stores its marks
                if mark.name == "operation":
                    found[mark.args[0]].append(f"{module_info.name}::{name}")
    return found


def test_every_operation_in_the_spec_has_a_smoke_test(committed_spec: dict[str, Any]) -> None:
    missing = sorted(operations(committed_spec).keys() - marked_operations().keys())

    assert not missing, "no smoke test for:\n  " + "\n  ".join(missing)


def test_every_smoke_test_names_an_operation_in_the_spec(committed_spec: dict[str, Any]) -> None:
    spec_operations = operations(committed_spec)

    unknown = {op: tests for op, tests in marked_operations().items() if op not in spec_operations}

    assert not unknown, "marked with an operation the spec doesn't have:\n  " + "\n  ".join(
        f"{op}: {', '.join(tests)}" for op, tests in sorted(unknown.items())
    )
