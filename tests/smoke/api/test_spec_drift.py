"""The running API serves the spec the models were generated from.

If this fails, every schema check in every stage compares responses against an outdated contract,
so it is the first thing to fix. The failure lists what moved and how to update schemas/.
"""
from typing import Any

from qa.api import ConduitApi
from qa.assertions import expect_ok, expect_same_spec
from qa.utils.config import Settings


def test_running_api_matches_the_committed_spec(api: ConduitApi, settings: Settings, committed_spec: dict[str, Any]) -> None:
    live_spec = expect_ok(api.openapi_spec(settings.conduit_spec_url), dict[str, Any])

    expect_same_spec(live_spec, committed_spec)
