"""Links tests to Jira issues and collects results per issue.

    @pytest.mark.jira("RW-101")
    def test_something(): ...

    pytest --jira-results reports/jira-results.json

Two outputs:
- JUnit XML: each test gets a <property name="jira" value="RW-101"/>. Xray and Zephyr can import
  JUnit files with these properties, which often makes a custom upload unnecessary.
- --jira-results: a JSON summary per issue, the payload you'd send to a test management API.

Works with pytest-xdist: workers send their reports to the main process, which writes the file.
"""
import json
from pathlib import Path
from typing import Literal, TypedDict

import pytest

Outcome = Literal["passed", "failed", "skipped", "xpassed", "xfailed", "error"]
FAILING: tuple[Outcome, ...] = ("failed", "error", "xpassed")


class TestResult(TypedDict):
    """One test's final result, as it is listed under each of its issues."""

    test: str
    outcome: Outcome
    duration_s: float


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption("--jira-results", metavar="PATH", default=None, help="write test results per Jira issue to this JSON file")


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "jira(*keys): link the test to one or more Jira issues")
    path = config.getoption("--jira-results")
    if path and not hasattr(config, "workerinput"):  # only the main process collects and writes
        config.pluginmanager.register(JiraResults(Path(path)), "qa-jira-results")


def pytest_itemcollected(item: pytest.Item) -> None:
    # At collection, not setup: a skip marker stops a test before any setup hook of ours runs, and
    # the test would vanish from the summary. user_properties travel with the test reports, also
    # from xdist workers, and end up in JUnit XML.
    for marker in item.iter_markers("jira"):
        for key in marker.args:
            item.user_properties.append(("jira", key))


def _outcome(report: pytest.TestReport) -> Outcome | None:
    """One final outcome per test, from its setup/call/teardown reports."""
    if hasattr(report, "wasxfail"):
        return "xpassed" if report.passed else "xfailed"
    if report.when == "call":
        return report.outcome  # passed / failed / skipped
    if report.failed:
        return "error"  # a fixture failed in setup or teardown
    if report.skipped:
        return "skipped"
    return None


def _status(outcomes: list[Outcome]) -> str:
    """The issue's status from its tests' outcomes. FAILED wins; SKIPPED only when none of its tests
    ran, so an issue nothing checked never shows as PASSED."""
    if any(outcome in FAILING for outcome in outcomes):
        return "FAILED"
    if all(outcome == "skipped" for outcome in outcomes):
        return "SKIPPED"
    return "PASSED"


class JiraResults:
    """Collects the results of one pytest session and writes them per issue at its end.

    One instance per session, registered in pytest_configure, so two sessions in one process (a
    test of this plugin running pytest inside pytest) never mix their results.
    """

    def __init__(self, path: Path) -> None:
        self.path = path
        self.results: list[tuple[list[str], TestResult]] = []  # (the test's Jira keys, its result)

    @pytest.hookimpl(trylast=True)
    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        keys = [str(value) for name, value in report.user_properties if name == "jira"]
        outcome = _outcome(report)
        if keys and outcome:
            self.results.append((keys, TestResult(test=report.nodeid, outcome=outcome, duration_s=round(report.duration, 3))))

    def pytest_sessionfinish(self) -> None:
        # The last outcome of a test wins: a call failure is replaced by a teardown error, for example.
        by_test: dict[str, tuple[list[str], TestResult]] = {}
        for keys, result in self.results:
            by_test[result["test"]] = (keys, result)

        issues: dict[str, list[TestResult]] = {}
        for keys, result in by_test.values():
            for key in keys:
                issues.setdefault(key, []).append(result)

        summary = {
            key: {"status": _status([t["outcome"] for t in tests]), "tests": tests} for key, tests in sorted(issues.items())
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        # TODO: send `summary` to your test management tool here (e.g. Xray's import API).
