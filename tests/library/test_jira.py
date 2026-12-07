"""The Jira plugin (qa/reporting/jira.py), run on small test files in a pytest session of their own
(pytester). The summary it writes is what a test management tool would receive, so a wrong outcome
there becomes a wrong status in Jira.
"""
import json
import textwrap
from typing import Any
from xml.etree import ElementTree

import pytest

# pytest-playwright's soft-assertion hook can't run inside another pytest session, and these files
# don't need a browser. No cache folder in the temporary directory either.
INNER_ARGS = ("-p", "no:playwright", "-p", "no:cacheprovider")


def write(pytester: pytest.Pytester, source: str) -> None:
    pytester.makepyfile(test_sample=textwrap.dedent(source))


def run(pytester: pytest.Pytester, *args: str) -> dict[str, Any]:
    """Runs the files written so far with --jira-results and returns the summary the plugin wrote."""
    pytester.runpytest("--jira-results=jira.json", *INNER_ARGS, *args)
    return json.loads((pytester.path / "jira.json").read_text(encoding="utf-8"))


def linked_tests(summary: dict[str, Any], key: str) -> list[str]:
    return [test["test"] for test in summary[key]["tests"]]


def test_each_key_lists_its_tests_and_unlinked_tests_are_left_out(pytester: pytest.Pytester) -> None:
    write(pytester, """
        import pytest

        @pytest.mark.jira("RW-1")
        def test_one(): pass

        @pytest.mark.jira("RW-1")
        def test_two(): pass

        @pytest.mark.jira("RW-2")
        def test_three(): pass

        def test_not_linked(): pass
    """)

    summary = run(pytester)

    assert list(summary) == ["RW-1", "RW-2"]
    assert linked_tests(summary, "RW-1") == ["test_sample.py::test_one", "test_sample.py::test_two"]
    assert linked_tests(summary, "RW-2") == ["test_sample.py::test_three"]


def test_a_test_with_several_keys_counts_for_each(pytester: pytest.Pytester) -> None:
    write(pytester, """
        import pytest

        @pytest.mark.jira("RW-1", "RW-2")
        def test_both(): pass
    """)

    summary = run(pytester)

    assert linked_tests(summary, "RW-1") == linked_tests(summary, "RW-2") == ["test_sample.py::test_both"]


def test_a_key_on_a_parametrize_case_links_only_that_case(pytester: pytest.Pytester) -> None:
    # The way tests/component/api links GET, PUT and DELETE cases of one test to different issues.
    write(pytester, """
        import pytest

        @pytest.mark.parametrize("n", [pytest.param(1, marks=pytest.mark.jira("RW-1")), pytest.param(2)])
        def test_case(n): pass
    """)

    summary = run(pytester)

    assert list(summary) == ["RW-1"]
    assert linked_tests(summary, "RW-1") == ["test_sample.py::test_case[1]"]


@pytest.mark.parametrize(
    ("source", "outcome", "status"),
    [
        pytest.param("def test_it(): pass", "passed", "PASSED", id="pass"),
        pytest.param("def test_it(): assert False", "failed", "FAILED", id="fail"),
        pytest.param("@pytest.mark.skip(reason='later')\ndef test_it(): pass", "skipped", "SKIPPED", id="skip marker"),
        pytest.param("def test_it(): pytest.skip('not here')", "skipped", "SKIPPED", id="skip in the test"),
        pytest.param("@pytest.mark.xfail(reason='bug')\ndef test_it(): assert False", "xfailed", "PASSED", id="xfail"),
        pytest.param("@pytest.mark.xfail(reason='bug')\ndef test_it(): pass", "xpassed", "FAILED", id="xpass"),
        pytest.param("@pytest.mark.xfail(strict=True, reason='bug')\ndef test_it(): pass", "failed", "FAILED", id="strict xpass"),
        pytest.param(
            "@pytest.fixture\ndef broken():\n    raise RuntimeError\n\ndef test_it(broken): pass", "error", "FAILED", id="setup error"
        ),
        pytest.param(
            "@pytest.fixture\ndef broken():\n    yield\n    raise RuntimeError\n\ndef test_it(broken): pass",
            "error",
            "FAILED",
            id="teardown error after a pass",
        ),
    ],
)
def test_the_outcome_and_the_issue_status(pytester: pytest.Pytester, source: str, outcome: str, status: str) -> None:
    write(pytester, "import pytest\n\npytestmark = pytest.mark.jira('RW-1')\n\n" + source)

    issue = run(pytester)["RW-1"]

    assert [test["outcome"] for test in issue["tests"]] == [outcome]
    assert issue["status"] == status


def test_one_failed_test_fails_the_issue(pytester: pytest.Pytester) -> None:
    write(pytester, """
        import pytest

        pytestmark = pytest.mark.jira("RW-1")

        def test_passes(): pass

        def test_fails(): assert False
    """)

    assert run(pytester)["RW-1"]["status"] == "FAILED"


def test_a_skipped_test_beside_a_passed_one_leaves_the_issue_passed(pytester: pytest.Pytester) -> None:
    # SKIPPED is for an issue nothing checked; the skipped test still shows with its own outcome.
    write(pytester, """
        import pytest

        pytestmark = pytest.mark.jira("RW-1")

        def test_passes(): pass

        @pytest.mark.skip(reason="later")
        def test_skipped(): pass
    """)

    issue = run(pytester)["RW-1"]

    assert issue["status"] == "PASSED"
    assert [test["outcome"] for test in issue["tests"]] == ["passed", "skipped"]


def test_without_the_option_no_file_is_written(pytester: pytest.Pytester) -> None:
    write(pytester, """
        import pytest

        @pytest.mark.jira("RW-1")
        def test_one(): pass
    """)

    pytester.runpytest(*INNER_ARGS).assert_outcomes(passed=1)

    assert list(pytester.path.glob("*.json")) == []


def test_two_sessions_in_one_process_keep_their_own_results(pytester: pytest.Pytester) -> None:
    write(pytester, """
        import pytest

        @pytest.mark.jira("RW-1")
        def test_first(): pass
    """)
    run(pytester)
    write(pytester, """
        import pytest

        @pytest.mark.jira("RW-2")
        def test_second(): pass
    """)

    summary = run(pytester)

    assert list(summary) == ["RW-2"]


def test_keys_reach_the_junit_xml_as_properties(pytester: pytest.Pytester) -> None:
    write(pytester, """
        import pytest

        @pytest.mark.jira("RW-1", "RW-2")
        def test_one(): pass
    """)

    pytester.runpytest("--junitxml=junit.xml", *INNER_ARGS)

    properties = ElementTree.parse(pytester.path / "junit.xml").iter("property")
    assert [(p.get("name"), p.get("value")) for p in properties] == [("jira", "RW-1"), ("jira", "RW-2")]


def test_with_xdist_the_main_process_writes_every_workers_tests(pytester: pytest.Pytester) -> None:
    write(pytester, """
        import pytest

        pytestmark = pytest.mark.jira("RW-1")

        @pytest.mark.parametrize("n", range(4))
        def test_case(n): pass
    """)

    summary = run(pytester, "-n", "2")

    assert sorted(linked_tests(summary, "RW-1")) == [f"test_sample.py::test_case[{n}]" for n in range(4)]
