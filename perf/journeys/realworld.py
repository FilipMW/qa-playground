"""The chained reader journey against the RealWorld API (http://localhost:8000).

Each iteration: log in -> browse the global feed -> open an article -> read its comments
-> (some readers) favourite it, follow its author, comment -> (a few) publish their own article
-> check the feed of followed authors. Each step uses data from the step before:
token -> article slug -> author username.

  uv run locust -f perf/journeys/realworld.py --host http://localhost:8000 --headless -u 20 -r 5 -t 1m --p95-ms 500 --max-fail-ratio 0.01

The mix is set in perf/config.py (PERF_RW_* env vars).
"""
import logging
import random
import uuid

import httpx
from locust import FastHttpUser, between, events, task
from locust.env import Environment
from locust.runners import WorkerRunner

from perf import config, thresholds  # noqa: F401  (thresholds registers --p95-ms and friends)
from perf.functions import realworld as rw
from perf.helpers.random_utils import chance
from perf.scenarios import ScenarioShape  # noqa: F401  (load / stress profile when PERF_SCENARIO is set)

logging.getLogger("httpx").setLevel(logging.WARNING)  # the seeding requests below would log one line each

funnel = {"journeys": 0, "articles_read": 0, "favorites": 0, "follows": 0, "comments": 0, "published": 0}


@events.test_start.add_listener
def _seed_articles(environment: Environment, **_kwargs) -> None:
    """Runs once before the load starts (k6: setup()). A fresh database has no articles, and a
    journey that finds nothing to read would only measure empty responses. Done with plain httpx,
    so the seeding isn't counted in the load test's stats."""
    if isinstance(environment.runner, WorkerRunner) or not environment.host:
        return  # in distributed mode only the master seeds
    name = f"seed_{uuid.uuid4().hex[:8]}"
    with httpx.Client(base_url=environment.host, timeout=10) as http:
        user = {"username": name, "email": f"{name}@example.com", "password": rw.PASSWORD}
        token = http.post("/api/users", json={"user": user}).raise_for_status().json()["user"]["token"]
        for i in range(config.RW_SEED_ARTICLES):
            article = {"title": f"Seed {name} {i}", "description": "seed", "body": "seed body " * 30, "tagList": ["seed"]}
            http.post("/api/articles", json={"article": article}, headers={"Authorization": f"Token {token}"}).raise_for_status()
    print(f"seeded {config.RW_SEED_ARTICLES} articles by {name}")


class Reader(FastHttpUser):
    wait_time = between(1, 3)

    def on_start(self) -> None:
        """Once per simulated user: sign up, and remember what it has done across journeys."""
        self.account = rw.sign_up(self.client)
        self.favorited: set[str] = set()  # the API rejects favouriting or following twice,
        self.following: set[str] = set()  # so the user remembers, like a real one would

    @task
    def reader_journey(self) -> None:
        if not self.account:
            return
        funnel["journeys"] += 1
        token = rw.log_in(self.client, self.account["email"])
        if not token:
            return

        articles = rw.browse_global_feed(self.client, token, pages=random.randint(1, config.RW_FEED_PAGES_MAX))
        if not articles:
            return
        article = rw.open_article(self.client, token, random.choice(articles)["slug"])
        if article is None:
            return
        if rw.read_comments(self.client, token, article["slug"]) is None:
            return
        funnel["articles_read"] += 1

        slug, author = article["slug"], article["author"]["username"]
        if slug not in self.favorited and chance(config.RW_FAVORITE_CHANCE) and rw.favorite(self.client, token, slug):
            self.favorited.add(slug)
            funnel["favorites"] += 1
        can_follow = author != self.account["username"] and author not in self.following
        if can_follow and chance(config.RW_FOLLOW_CHANCE) and rw.follow(self.client, token, author):
            self.following.add(author)
            funnel["follows"] += 1
        if chance(config.RW_COMMENT_CHANCE) and rw.comment(self.client, token, slug, "Great read, thanks!"):
            funnel["comments"] += 1

        if chance(config.RW_PUBLISH_CHANCE) and rw.publish(self.client, token):
            funnel["published"] += 1

        if self.following:
            rw.followed_feed(self.client, token)


@events.quitting.add_listener
def _print_funnel(**_kwargs) -> None:
    j = max(funnel["journeys"], 1)
    print(
        f"\nfunnel: {funnel['journeys']} journeys -> {funnel['articles_read']} articles read ({funnel['articles_read'] / j:.0%}); "
        f"{funnel['favorites']} favourites, {funnel['follows']} follows, {funnel['comments']} comments, {funnel['published']} published"
    )
