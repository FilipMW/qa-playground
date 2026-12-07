"""The RealWorld ("Conduit") API: one method per endpoint, returning the raw httpx.Response.

Request bodies are the models generated from the OpenAPI spec (qa.models.conduit), so a wrong
field name fails before anything is sent. Tests decide what to expect, with qa.assertions:
`expect_ok(api.get_article(slug), ArticleInResponse)` or `expect_error(resp, 403)`.

Conduit sends its JWT as `Authorization: Token <jwt>`, not `Bearer`:

    api = ConduitApi(url)                      # anonymous
    api = ConduitApi(url, user=account)        # logged in as `account` (a UserAccount with a token)
"""
from collections.abc import Generator
from dataclasses import dataclass
from typing import Any

import httpx
from pydantic import BaseModel

from qa.api.base import BaseApi
from qa.models.conduit import ArticleInCreate, ArticleInUpdate, CommentInCreate, UserInCreate, UserInLogin, UserInUpdate


@dataclass
class UserAccount:
    """A test account as the test knows it: the password stays, and the token arrives on sign-up."""

    username: str
    email: str
    password: str
    token: str | None = None


class TokenAuth(httpx.Auth):
    def __init__(self, token: str) -> None:
        self.token = token

    def auth_flow(self, request: httpx.Request) -> Generator[httpx.Request, httpx.Response]:
        request.headers["Authorization"] = f"Token {self.token}"
        yield request


def wrap_body(key: str, model: BaseModel) -> dict[str, Any]:
    """Conduit nests every body under one key: {"user": {...}}, {"article": {...}}."""
    return {key: model.model_dump(mode="json", by_alias=True, exclude_none=True)}


class ConduitApi(BaseApi):
    def __init__(
        self,
        base_url: str,
        *,
        user: UserAccount | None = None,
        token: str | None = None,
        timeout: float = 10.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        super().__init__(base_url, timeout=timeout, transport=transport)
        self.user = user  # who this client is logged in as, if it was made for an account
        token = token or (user.token if user else None)
        self.auth = TokenAuth(token) if token else None

    # --- users and profiles -----------------------------------------------------
    def register(self, account: UserAccount) -> httpx.Response:
        body = UserInCreate(username=account.username, email=account.email, password=account.password)
        return self.request("POST", "/users", json=wrap_body("user", body), authenticated=False)

    def login(self, email: str, password: str) -> httpx.Response:
        body = UserInLogin(email=email, password=password)
        return self.request("POST", "/users/login", json=wrap_body("user", body), authenticated=False)

    def current_user(self) -> httpx.Response:
        return self.request("GET", "/user")

    def update_user(self, **fields: Any) -> httpx.Response:
        """update_user(bio="...") changes only the fields given."""
        return self.request("PUT", "/user", json=wrap_body("user", UserInUpdate(**fields)))

    def get_profile(self, username: str) -> httpx.Response:
        return self.request("GET", f"/profiles/{username}")

    def follow(self, username: str) -> httpx.Response:
        return self.request("POST", f"/profiles/{username}/follow")

    def unfollow(self, username: str) -> httpx.Response:
        return self.request("DELETE", f"/profiles/{username}/follow")

    # --- articles -----------------------------------------------------------------
    def list_articles(
        self,
        *,
        author: str | None = None,
        tag: str | None = None,
        favorited: str | None = None,
        limit: int | None = None,
        offset: int | None = None,
    ) -> httpx.Response:
        params = {"author": author, "tag": tag, "favorited": favorited, "limit": limit, "offset": offset}
        return self.request("GET", "/articles", params=params)

    def feed(self, *, limit: int | None = None, offset: int | None = None) -> httpx.Response:
        """Articles by the authors this user follows."""
        return self.request("GET", "/articles/feed", params={"limit": limit, "offset": offset})

    def get_article(self, slug: str) -> httpx.Response:
        return self.request("GET", f"/articles/{slug}")

    def create_article(self, article: ArticleInCreate) -> httpx.Response:
        return self.request("POST", "/articles", json=wrap_body("article", article))

    def update_article(self, slug: str, **fields: Any) -> httpx.Response:
        """update_article(slug, body="...") changes only the fields given. A new title changes the slug."""
        return self.request("PUT", f"/articles/{slug}", json=wrap_body("article", ArticleInUpdate(**fields)))

    def delete_article(self, slug: str) -> httpx.Response:
        return self.request("DELETE", f"/articles/{slug}")

    def favorite(self, slug: str) -> httpx.Response:
        return self.request("POST", f"/articles/{slug}/favorite")

    def unfavorite(self, slug: str) -> httpx.Response:
        return self.request("DELETE", f"/articles/{slug}/favorite")

    # --- comments and tags ----------------------------------------------------------
    def add_comment(self, slug: str, body: str) -> httpx.Response:
        return self.request("POST", f"/articles/{slug}/comments", json=wrap_body("comment", CommentInCreate(body=body)))

    def list_comments(self, slug: str) -> httpx.Response:
        return self.request("GET", f"/articles/{slug}/comments")

    def delete_comment(self, slug: str, comment_id: int) -> httpx.Response:
        return self.request("DELETE", f"/articles/{slug}/comments/{comment_id}")

    def tags(self) -> httpx.Response:
        return self.request("GET", "/tags", authenticated=False)

    # --- the API's own description ----------------------------------------------------
    def openapi_spec(self, url: str) -> httpx.Response:
        """The OpenAPI document the running API serves. It lives outside /api, so pass its full
        URL: Settings.conduit_spec_url."""
        return self.request("GET", url, authenticated=False)
