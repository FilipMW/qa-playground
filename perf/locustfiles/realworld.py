"""The chained reader journey against the RealWorld API (http://localhost:8000).

Each iteration: log in -> browse the global feed -> open an article -> read its comments
-> (some readers) favourite it, follow its author, comment -> (a few) publish their own article
-> check the feed of followed authors. Each step uses data from the step before:
token -> article slug -> author username.

  uv run locust -f perf/locustfiles/realworld.py --headless -u 20 -r 5 -t 1m --p95-ms 500 --max-fail-ratio 0.01

The mix is set with the options in _add_arguments below, e.g. --comment-chance 0.5, or the env
var LOCUST_COMMENT_CHANCE. They also show in the web UI.
"""
import logging
import random
from collections import Counter
from typing import Any

from locust import between, events, run_single_user, task
from locust.argument_parser import LocustArgumentParser
from locust.env import Environment
from locust.exception import StopUser
from locust.runners import WorkerRunner

from perf.common import thresholds  # noqa: F401  (registers --p95-ms and friends)
from perf.common.conduit import ConduitUser
from perf.common.seed import seed_articles
from qa.builders.conduit import new_user

log = logging.getLogger(__name__)
logging.getLogger("qa.api").setLevel(logging.WARNING)  # the seeding requests would log one line each

funnel: Counter[str] = Counter()  # how far the journeys got; logged when the run ends


@events.init_command_line_parser.add_listener
def _add_arguments(parser: LocustArgumentParser) -> None:
    parser.add_argument(
        "--seed-articles",
        type=int,
        default=20,
        env_var="LOCUST_SEED_ARTICLES",
        help="Articles created before the run, so the feed isn't empty",
    )
    parser.add_argument(
        "--feed-pages-max",
        type=int,
        default=2,
        env_var="LOCUST_FEED_PAGES_MAX",
        help="Global feed pages viewed per journey: 1..max",
    )
    parser.add_argument(
        "--favorite-chance",
        type=float,
        default=0.3,
        env_var="LOCUST_FAVORITE_CHANCE",
        help="Chance that a reader favourites the article",
    )
    parser.add_argument(
        "--follow-chance",
        type=float,
        default=0.2,
        env_var="LOCUST_FOLLOW_CHANCE",
        help="Chance that a reader follows its author",
    )
    parser.add_argument(
        "--comment-chance",
        type=float,
        default=0.25,
        env_var="LOCUST_COMMENT_CHANCE",
        help="Chance that a reader comments on it",
    )
    parser.add_argument(
        "--publish-chance",
        type=float,
        default=0.1,
        env_var="LOCUST_PUBLISH_CHANCE",
        help="Chance that a reader also publishes an article of their own",
    )


@events.init.add_listener
def _default_host(environment: Environment, **_kwargs: Any) -> None:
    """Without --host, Locust leaves environment.host empty and each user falls back to its class's
    host. Fill it in from Reader, so the seeding below goes where the users go."""
    environment.host = environment.host or Reader.host


@events.test_start.add_listener
def _seed_articles(environment: Environment, **_kwargs: Any) -> None:
    """Runs once before the load starts (k6: setup()): articles for the readers to read."""
    if isinstance(environment.runner, WorkerRunner):
        return  # in distributed mode only the master seeds
    if environment.parsed_options is None:
        raise RuntimeError("no parsed options: run this through locust or run_single_user")
    seed_articles(environment, environment.parsed_options.seed_articles)


def _chance(probability: float) -> bool:
    """True with the given probability: _chance(0.3) is true about 30% of the time."""
    return random.random() < probability


class Reader(ConduitUser):
    wait_time = between(1, 3)

    def on_start(self) -> None:
        """Once per simulated user: sign up, and remember what it has done across journeys."""
        self.account = new_user()
        if not self.sign_up(self.account):
            self.trace("sign-up failed: this user stops")
            raise StopUser  # an idle user would still count as load
        self.trace("signed up as %s", self.account.username)
        self.journeys = 0
        self.favorited: set[str] = set()  # the API rejects favouriting or following twice,
        self.following: set[str] = set()  # so the user remembers, like a real one would

    @task
    def reader_journey(self) -> None:
        opts = self.environment.parsed_options
        if opts is None:
            raise RuntimeError("no parsed options: run this through locust or run_single_user")
        funnel["journeys"] += 1
        self.journeys += 1
        self.trace("journey %s starts", self.journeys)
        if not self.log_in(self.account):
            self.trace("journey stopped: log-in failed")
            return

        articles = self.browse_global_feed(pages=random.randint(1, opts.feed_pages_max))
        if not articles:
            self.trace("journey stopped: the global feed is empty")
            return
        article = self.open_article(random.choice(articles)["slug"])
        if article is None:
            self.trace("journey stopped: the article didn't open")
            return
        if self.read_comments(article["slug"]) is None:
            self.trace("journey stopped: the comments of %s didn't load", article["slug"])
            return
        funnel["articles_read"] += 1

        slug, author = article["slug"], article["author"]["username"]
        if slug in self.favorited:
            self.trace("doesn't favourite %s: already did", slug)
        elif not _chance(opts.favorite_chance):
            self.trace("doesn't favourite %s: not this time", slug)
        elif self.favorite(slug):
            self.favorited.add(slug)
            funnel["favorites"] += 1

        if author == self.account.username:
            self.trace("doesn't follow %s: that's this user", author)
        elif author in self.following:
            self.trace("doesn't follow %s: already does", author)
        elif not _chance(opts.follow_chance):
            self.trace("doesn't follow %s: not this time", author)
        elif self.follow(author):
            self.following.add(author)
            funnel["follows"] += 1

        if not _chance(opts.comment_chance):
            self.trace("doesn't comment: not this time")
        elif self.comment(slug, "Great read, thanks!"):
            funnel["comments"] += 1

        if not _chance(opts.publish_chance):
            self.trace("doesn't publish: not this time")
        elif self.publish():
            funnel["published"] += 1

        if self.following:
            self.followed_feed()
        else:
            self.trace("skips the followed feed: follows nobody yet")


@events.quitting.add_listener
def _log_funnel(**_kwargs: Any) -> None:
    j = max(funnel["journeys"], 1)
    log.info(
        "funnel: %s journeys -> %s articles read (%.0f%%); %s favourites, %s follows, %s comments, %s published",
        funnel["journeys"],
        funnel["articles_read"],
        funnel["articles_read"] / j * 100,
        funnel["favorites"],
        funnel["follows"],
        funnel["comments"],
        funnel["published"],
    )


if __name__ == "__main__":
    # `uv run python perf/locustfiles/realworld.py`: one Reader, in this process, until Ctrl+C.
    # For debugging: breakpoints work, and with DEBUG_MODE=true every step is logged.
    run_single_user(Reader)
