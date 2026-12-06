"""ConduitUser: a Locust user that knows the RealWorld API, with one method per request.

It is the load-test counterpart of qa.api.ConduitApi, but it can't reuse that class: Locust counts
only the requests sent through its own client (self.client). So every request here goes through
that client, with a `name` that groups it in the stats and `catch_response`, so that a wrong status
counts as a failure.

Every method has the same contract: send one request, check it, and return what the next step
needs, or None / False when it failed (the journey then stops). Request bodies are built from the
same generated models and builders as the functional tests use, so a renamed field fails here too.

RealWorld authenticates with `Authorization: Token <jwt>`, not Bearer. log_in() keeps the token
on the user, and every later request sends it.
"""
from typing import Any

from locust import FastHttpUser
from locust.env import Environment

from perf.common.debug import TracedUser
from qa.api.conduit import UserAccount, wrap_body
from qa.builders.conduit import new_article
from qa.models.conduit import CommentInCreate, UserInCreate, UserInLogin

type Json = dict[str, Any]


class ConduitUser(TracedUser, FastHttpUser):
    abstract = True  # a base class: Locust doesn't run it, only its subclasses
    host = "http://localhost:8000"  # the default; --host overrides it

    # Locust assigns this without a type, so pyright would see Unknown and check nothing read from it.
    environment: Environment
    token: str | None = None

    def _call(self, method: str, path: str, *, name: str, expect: int, json: Json | None = None, auth: bool = True) -> Json | None:
        """Sends one request and returns its JSON body, or None after marking it failed."""
        headers = {"Authorization": f"Token {self.token}"} if auth and self.token else None
        with self.client.request(method, f"/api{path}", name=name, json=json, headers=headers, catch_response=True) as resp:
            if resp.status_code != expect:
                resp.failure(f"expected {expect}, got {resp.status_code}: {(resp.text or '')[:200]}")
                return None
            return resp.json()

    # --- users and profiles -----------------------------------------------------
    def sign_up(self, account: UserAccount) -> bool:
        body = wrap_body("user", UserInCreate(username=account.username, email=account.email, password=account.password))
        return self._call("POST", "/users", name="users:sign_up", expect=201, json=body, auth=False) is not None

    def log_in(self, account: UserAccount) -> bool:
        """Logs in and keeps the token for the requests that follow."""
        body = wrap_body("user", UserInLogin(email=account.email, password=account.password))
        data = self._call("POST", "/users/login", name="users:log_in", expect=200, json=body, auth=False)
        self.token = data["user"]["token"] if data else None
        return self.token is not None

    def follow(self, username: str) -> bool:
        return self._call("POST", f"/profiles/{username}/follow", name="profiles:follow", expect=200) is not None

    # --- articles -----------------------------------------------------------------
    def browse_global_feed(self, pages: int, page_size: int = 10) -> list[Json]:
        """Views `pages` pages of the global feed and returns every article seen."""
        seen: list[Json] = []
        for page in range(pages):
            data = self._call("GET", f"/articles?limit={page_size}&offset={page * page_size}", name="articles:global_feed", expect=200)
            if data is None:
                break
            seen.extend(data["articles"])
            if len(data["articles"]) < page_size:
                break  # last page
        return seen

    def followed_feed(self) -> list[Json] | None:
        """Articles by authors this user follows."""
        data = self._call("GET", "/articles/feed?limit=10", name="articles:followed_feed", expect=200)
        return data["articles"] if data else None

    def open_article(self, slug: str) -> Json | None:
        data = self._call("GET", f"/articles/{slug}", name="articles:open", expect=200)
        return data["article"] if data else None

    def publish(self) -> str | None:
        """Publishes a new article and returns its slug."""
        data = self._call("POST", "/articles", name="articles:publish", expect=201, json=wrap_body("article", new_article(tags=["load"])))
        return data["article"]["slug"] if data else None

    def favorite(self, slug: str) -> bool:
        return self._call("POST", f"/articles/{slug}/favorite", name="articles:favorite", expect=200) is not None

    # --- comments -----------------------------------------------------------------
    def read_comments(self, slug: str) -> list[Json] | None:
        data = self._call("GET", f"/articles/{slug}/comments", name="comments:list", expect=200)
        return data["comments"] if data else None

    def comment(self, slug: str, body: str) -> Json | None:
        body_json = wrap_body("comment", CommentInCreate(body=body))
        data = self._call("POST", f"/articles/{slug}/comments", name="comments:add", expect=201, json=body_json)
        return data["comment"] if data else None
