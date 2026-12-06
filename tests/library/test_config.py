"""Settings in qa.utils.config that are derived rather than read: no server needed."""
import pytest

from qa.utils.config import Settings


@pytest.mark.parametrize(
    "conduit_url",
    [
        pytest.param("http://backend:8000/api", id="api-root"),
        pytest.param("http://backend:8000/api/", id="trailing-slash"),
        pytest.param("http://backend:8000", id="app-root"),
    ],
)
def test_conduit_spec_url_is_at_the_app_root(conduit_url: str) -> None:
    assert Settings(conduit_url=conduit_url).conduit_spec_url == "http://backend:8000/openapi.json"
