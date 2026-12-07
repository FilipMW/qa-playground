"""The Conduit API client on a mock transport: what each call actually sends. No server needed.

Every API test trusts the client to send what the test asked for: the right credentials or none,
only the fields given, and every query parameter that has a value, 0 included.
"""
import json
from collections.abc import Callable, Iterator
from typing import Any

import httpx
import pytest

from qa.api import ConduitApi, UserAccount
from qa.builders.conduit import new_article, new_user

TOKEN = "header.payload.signature"


@pytest.fixture
def sent() -> list[httpx.Request]:
    """Every request the clients of this test sent, in order."""
    return []


@pytest.fixture
def make_api(sent: list[httpx.Request]) -> Iterator[Callable[..., ConduitApi]]:
    """make_api(user=..., token=...) gives a client whose requests land in `sent`, each answered
    with an empty 200."""
    clients: list[ConduitApi] = []

    def answer(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return httpx.Response(200, json={})

    def make(**kwargs: Any) -> ConduitApi:
        clients.append(ConduitApi("http://test/api", transport=httpx.MockTransport(answer), **kwargs))
        return clients[-1]

    yield make
    for client in clients:
        client.close()


def body(request: httpx.Request) -> Any:
    return json.loads(request.content)


def test_an_anonymous_client_sends_no_credentials(make_api: Callable[..., ConduitApi], sent: list[httpx.Request]) -> None:
    make_api().current_user()

    assert "Authorization" not in sent[0].headers


@pytest.mark.parametrize(
    "credentials",
    [
        pytest.param({"user": UserAccount("ann", "ann@example.com", "pw", token=TOKEN)}, id="account"),
        pytest.param({"token": TOKEN}, id="token alone"),
    ],
)
def test_a_logged_in_client_sends_its_token_with_the_token_prefix(
    make_api: Callable[..., ConduitApi], sent: list[httpx.Request], credentials: dict[str, Any]
) -> None:
    make_api(**credentials).current_user()

    assert sent[0].headers["Authorization"] == f"Token {TOKEN}"  # Conduit's prefix, not Bearer


@pytest.mark.parametrize(
    "call",
    [
        pytest.param(lambda api: api.register(new_user()), id="register"),
        pytest.param(lambda api: api.login("ann@example.com", "pw"), id="login"),
        pytest.param(lambda api: api.tags(), id="tags"),
        pytest.param(lambda api: api.openapi_spec("http://test/openapi.json"), id="openapi spec"),
    ],
)
def test_public_calls_send_no_credentials_even_when_logged_in(
    make_api: Callable[..., ConduitApi], sent: list[httpx.Request], call: Callable[[ConduitApi], httpx.Response]
) -> None:
    call(make_api(token=TOKEN))

    assert "Authorization" not in sent[0].headers


def test_query_parameters_without_a_value_are_left_out_but_0_is_sent(
    make_api: Callable[..., ConduitApi], sent: list[httpx.Request]
) -> None:
    make_api().list_articles(author="ann", limit=0)

    assert dict(sent[0].url.params) == {"author": "ann", "limit": "0"}


@pytest.mark.parametrize(
    ("call", "expected"),
    [
        pytest.param(lambda api: api.update_user(bio="New bio"), {"user": {"bio": "New bio"}}, id="user"),
        pytest.param(lambda api: api.update_article("a-slug", body="New body"), {"article": {"body": "New body"}}, id="article"),
    ],
)
def test_an_update_sends_only_the_fields_given(
    make_api: Callable[..., ConduitApi],
    sent: list[httpx.Request],
    call: Callable[[ConduitApi], httpx.Response],
    expected: dict[str, Any],
) -> None:
    call(make_api(token=TOKEN))

    assert body(sent[0]) == expected


def test_an_empty_tag_list_is_sent_not_left_out(make_api: Callable[..., ConduitApi], sent: list[httpx.Request]) -> None:
    # Fields that are None are left out of request bodies; an empty list is a value and must stay.
    make_api(token=TOKEN).create_article(new_article(tags=[]))

    assert body(sent[0])["article"]["tagList"] == []
