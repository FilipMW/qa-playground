"""Low-level HTTP: one httpx client per API object, with request/response logging.

API objects (conduit.py) build on this and add one method per endpoint.
"""
import logging
import time
from types import TracebackType
from typing import Any, Self

import httpx
from pydantic import BaseModel

log = logging.getLogger("qa.api")
# httpx logs every request at INFO too; ours is more detailed, so keep only httpx warnings.
logging.getLogger("httpx").setLevel(logging.WARNING)

Json = dict[str, Any] | list[Any] | BaseModel | None


class BaseApi:
    def __init__(
        self,
        base_url: str,
        *,
        timeout: float = 10.0,
        headers: dict[str, str] | None = None,
        transport: httpx.BaseTransport | None = None,  # replaces the network, e.g. httpx.MockTransport in tests/library
    ) -> None:
        self.auth: httpx.Auth | None = None  # subclasses set this when the API needs credentials
        self._http = httpx.Client(
            base_url=base_url,
            timeout=timeout,
            headers=headers,
            transport=transport,
            event_hooks={"request": [self._log_request], "response": [self._log_response]},
        )

    # `with ConduitApi(...) as api:` closes the connection pool at the end.
    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None) -> None:
        self.close()

    def close(self) -> None:
        self._http.close()

    def request(
        self,
        method: str,
        path: str,
        *,
        json: Json = None,
        params: dict[str, Any] | None = None,
        authenticated: bool = True,
    ) -> httpx.Response:
        """Sends a request and returns the raw response; checking it is the caller's job.

        Pydantic models are serialised for you, with the API's field names (aliases).
        `authenticated=False` skips the credentials, for endpoints like sign-up and log-in.
        """
        if isinstance(json, BaseModel):
            json = json.model_dump(mode="json", by_alias=True, exclude_none=True)
        if params:
            params = {k: v for k, v in params.items() if v is not None}
        auth = self.auth if authenticated and self.auth is not None else None
        return self._http.request(method, path, json=json, params=params, auth=auth or httpx.USE_CLIENT_DEFAULT)

    # Logs go through Python logging. pytest shows them under "Captured log call" when a test fails,
    # and `pytest --log-cli-level=INFO` prints them live.
    @staticmethod
    def _log_request(request: httpx.Request) -> None:
        request.extensions["qa_started"] = time.perf_counter()
        body = request.content.decode(errors="replace")[:500] if request.content else ""
        log.info("-> %s %s %s", request.method, request.url, body)

    @staticmethod
    def _log_response(response: httpx.Response) -> None:
        response.read()
        elapsed_ms = (time.perf_counter() - response.request.extensions.get("qa_started", time.perf_counter())) * 1000
        log.info(
            "<- %s %s %s (%.0f ms) %s",
            response.status_code,
            response.request.method,
            response.request.url.path,
            elapsed_ms,
            response.text[:500],
        )
