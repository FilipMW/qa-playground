"""Test data a RealWorld load test needs before it starts: articles to read.

A fresh database has no articles, and a journey that finds nothing to read would only measure
empty responses. The seeding uses the qa library's ConduitApi (plain httpx), so its requests
aren't counted in the load test's stats. A locustfile calls it from a test_start listener (k6: setup()).
"""
import logging

import gevent
import httpx
from locust.env import Environment

from perf.common.thresholds import THRESHOLD_FAILED, fail_run
from qa.api.conduit import ConduitApi
from qa.assertions import expect_ok
from qa.builders.conduit import new_article, new_user
from qa.models.conduit import ArticleInResponse, UserInResponse

log = logging.getLogger(__name__)


def seed_articles(environment: Environment, count: int) -> None:
    """Registers an author and publishes `count` articles on environment.host.

    If that fails, the run stops with exit code 1: Locust would only log an exception raised in a
    listener and run the load anyway, against a site with nothing to read.
    """
    author = new_user()
    try:
        with ConduitApi(f"{environment.host}/api") as api:
            author.token = expect_ok(api.register(author), UserInResponse, status=201).user.token
        with ConduitApi(f"{environment.host}/api", user=author) as api:
            for _ in range(count):
                expect_ok(api.create_article(new_article(tags=["seed"])), ArticleInResponse, status=201)
    except (AssertionError, httpx.HTTPError):
        log.exception("seeding failed: stopping the run")
        fail_run(environment, THRESHOLD_FAILED)
        if environment.runner is None:  # run_single_user: no runner to stop, so end the process
            raise SystemExit(1) from None
        # Not runner.quit() right here: this runs inside runner.start(), which would go on to spawn
        # the users after we return, and Locust would then wait for -t before exiting. Quitting
        # once start() has returned ends the process at once.
        gevent.spawn(environment.runner.quit)
        return
    log.info("seeded %s articles by %s", count, author.username)
