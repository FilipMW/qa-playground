# Test automation in Python: RealWorld app

Functional, UI and performance tests for [RealWorld ("Conduit")](https://github.com/gothinkster/realworld), a Medium-style blogging app (FastAPI + React + Postgres), run by a Jenkins pipeline. The core is `src/qa`, a layered testing library with API clients, models generated from the OpenAPI spec, typed assertions, data builders, fixtures and page objects. pytest and Playwright tests are built on it, and Locust load and stress tests run beside it.

## Highlights

- **13 real bugs found in the app under test**, recorded as xfails or fixed in the deployment (see [Bugs found](#bugs-found)), including a blocking `async` handler that pushed p95 from ~300 ms to 2.1 s.
- **Schema-checked responses:** Pydantic models are generated from the committed OpenAPI spec and reject unknown fields, so every API test also checks the response contract.
- **A smoke gate on the API contract:** right after deployment, one stage checks that the running API serves the committed spec and calls every operation in it once. A new endpoint fails the smoke run until it has a test.
- **Tests split per CI stage** (library / smoke / component / e2e) and per interface (API / UI). Each folder runs as its own parallel pytest process.
- **Load and stress scenarios** as Locust `LoadTestShape`s, with k6-style thresholds, per-stage statistics and breaking-point detection. A stress run is gated on recovery.
- **Chained user journeys** in both e2e tests and load tests: each step uses the data the step before returned.
- **Jenkins as code:** a declarative pipeline, plus a local Jenkins configured entirely by JCasC and Job DSL. Each build gets its own Docker network, and results go to JUnit, HTML and Jira reports.

| What | Where |
|---|---|
| App under test: RealWorld, pinned commits, own Dockerfiles | `apps/realworld/` |
| perf-lab: a small service with latency and failures you control, to calibrate the load tests | `apps/perf-lab/` |
| OpenAPI spec of the RealWorld API (committed) | `schemas/` |
| The testing library | `src/qa/` |
| Tests: one folder per CI stage, then API / UI | `tests/library/`, `tests/smoke/`, `tests/component/`, `tests/e2e/` |
| Load and stress tests | `perf/` |
| Pipeline and local Jenkins | `Jenkinsfile`, `jenkins/` |

## Quick start

Needs Docker Desktop, Git and [uv](https://docs.astral.sh/uv/). uv installs Python 3.13 itself.

```powershell
bash scripts/setup-apps.sh            # clone the RealWorld apps at pinned commits
docker compose up -d --build --wait   # start everything under test
uv sync                               # .venv with all dependencies, and the qa package itself
uv run python scripts/codegen.py      # generate src/qa/models from schemas/
uv run playwright install chromium
uv run pytest -n auto                 # every test
uv run ruff check                     # lint (--fix applies the safe fixes)
uv run pyright                        # type check src/qa and perf (the same engine as VS Code's Pylance)
```

| Service | URL |
|---|---|
| RealWorld UI | http://localhost:4100 |
| RealWorld API | http://localhost:8000/api (docs: http://localhost:8000/docs) |
| perf-lab | http://localhost:8001/docs |

Stop with `docker compose down -v`.

## The library: `src/qa`

| Layer | Does |
|---|---|
| `utils/config.py` | typed settings from env vars / `.env` (see `.env.example`) |
| `api/base.py` | httpx client with request/response logging; failing tests show their HTTP traffic |
| `api/conduit.py` | `ConduitApi`: one method per endpoint, generated request models, `Token` auth |
| `models/` | Pydantic models generated from `schemas/conduit.openapi.json` (gitignored) |
| `assertions/` | `expect_ok(resp, Model)` returns a typed, schema-checked object; `expect_error(resp, 403, "message")`; `expect_no_content(resp)`; `expect_same_spec(live, committed)` names the operations and schemas that drifted |
| `builders/` | unique test data (`new_user()`, `new_article()`), so tests run in parallel against one database |
| `fixtures/base.py` | pytest plugin, available everywhere: `api` → `user` → `auth_api`, plus `api_factory` / `other_api` for several users |
| `fixtures/articles.py`, `fixtures/ui.py` | feature fixtures, opted into per folder: `article` → `comment`; `logged_in_page` |
| `pages/` | Playwright page objects shared by the component and e2e UI tests |
| `reporting/jira.py` | `@pytest.mark.jira("RW-101")` → JUnit property and a `--jira-results` JSON summary per issue |

A test reads like this:

```python
@pytest.mark.jira("RW-203")
def test_only_the_author_can_edit(other_api, auth_api, article):
    expect_error(other_api.update_article(article.slug, body="Rewritten"), 403, "not an author")

    unchanged = expect_ok(auth_api.get_article(article.slug), ArticleInResponse).article
    assert unchanged.body == article.body
```

### Schema and models

The spec in `schemas/` is committed, so an API change shows up in code review and CI doesn't need the API running to generate models:

```powershell
uv run python scripts/codegen.py           # schemas/ -> src/qa/models/
uv run python scripts/codegen.py --fetch   # first download a fresh spec from the running API
```

The models reject unknown fields (`extra="forbid"`), so every `expect_ok` also checks that the response matches the spec.

## Tests

The first folder level is the CI stage, the second the interface. Every leaf folder runs as its own pytest process (a parallel branch in Jenkins), so one folder's workers never pick up another folder's tests:

```
tests/
  library/          the testing library's own checks (src/qa), not the app: no apps needed
  smoke/
    api/            the running API serves the committed spec; one call per operation in it
  component/        one endpoint or one action at a time, plus edge cases
    api/            users, profiles, articles, comments, favourites, feed, tags
    ui/             login, editor, profile
  e2e/              whole user paths: each step uses what the step before returned
    api/            author: sign up -> publish -> edit -> reader feedback -> delete
    ui/             (planned) a new user's first session
```

| Stage | Jenkins branches and workers |
|---|---|
| Library | lint, type check, then one pytest process, before the apps start |
| Smoke | API `-n 4`, right after the apps start |
| Component | API `-n 4`, UI `-n 2` |
| E2E | API `-n 2`, UI `-n 1` |

Tests under `api/` get the `api` marker and tests under `ui/` the `ui` marker automatically (`tests/conftest.py`).

### Smoke: the API contract

`tests/smoke/api` answers one question before the longer stages run: is the deployed API the one the tests were written for?

- `test_spec_drift.py`: the running API's `/openapi.json` equals `schemas/conduit.openapi.json`. Otherwise the generated models are out of date, and the failure lists the operations and schemas that changed.
- One test per operation in the spec, marked `@pytest.mark.operation("GET /api/tags")`. Each makes the call and validates the response against the spec's model.
- `test_spec_coverage.py`: every operation in the spec has a marked test, and every marker names a real operation.

```powershell
uv run pytest tests/smoke -n 4
uv run pytest tests/component -n auto
uv run pytest tests/e2e/api --jira-results reports/jira.json
uv run pytest tests/component/ui --headed --slowmo 300
uv run pytest -m "not ui" -n auto
uv run pytest -k favorite -v --log-cli-level=INFO   # print the HTTP traffic live
```

### Bugs found

The functional bugs are xfails next to the feature they break. Most are strict: if one gets fixed upstream, the run fails with `XPASS(strict)` as a reminder to remove the marker. The feed-order bug is not strict, because the right order can also come back by chance.

| Bug | Found by |
|---|---|
| Profile pages are blank: the route `/@:username` doesn't match in React Router v6 | UI test |
| A wrong password blanks the login page, and a taken username the sign-up page: the backend's error format doesn't match the spec, and the frontend crashes on it | UI + API test |
| `articlesCount` is the page size, not the total the spec requires | load test |
| Renaming an article to another article's title gives 500: create checks that the slug is free, update doesn't | API edge-case test |
| A title with no letters or digits (`!!!`, an emoji) gets an empty slug: the article can't be opened, and every later such title is rejected as a duplicate | API edge-case test |
| A request without a valid token gets 403; the spec says 401 | API edge-case test |
| Signing up leaves the new, logged-in user on the sign-in page instead of the home page | UI edge-case test |
| The editor leaves for the home page before the API answers, so a rejected article disappears without a message | UI edge-case test |
| The editor has no login check: a logged-out visitor gets the form (the settings page sends them home) | UI edge-case test |
| Opening `/settings` by URL sends a logged-in user to the home page: the app counts as logged out until it has fetched the user | UI edge-case test |
| After a username change, the old token logs in whoever registers the old name next: the token holds only the username | E2E API edge-case test |
| The global feed has no sort order (no `ORDER BY`): usually oldest-first, sometimes not; the spec says newest first | a UI test that broke once the database had more than 10 articles |
| Log-in and sign-up block the server: an `async` handler runs bcrypt synchronously (~140 ms), and every other request queues behind it | load test: p95 2.1 s with one process; mitigated with 4 worker processes (`WEB_CONCURRENCY` in `apps/realworld/docker/backend.Dockerfile`), p95 ~300 ms |

## Performance tests: `perf/`

Laid out the way Locust's docs suggest: locustfiles, plus a package of shared code they import.

| Path | Does |
|---|---|
| `locustfiles/` | one per system under test: `realworld.py` (chained reader journey), `perflab.py` (calibration) |
| `shapes/` | load profiles, one `LoadTestShape` per file: `load.py`, `stress.py` |
| `common/conduit.py` | `ConduitUser`: a base `User` with one method per RealWorld request (send, check, return data for the next step) |
| `common/shapes.py` | `StagedShape`, the base of the shapes, with statistics per stage |
| `common/thresholds.py` | the gate: `--p95-ms`, `--p99-ms`, `--max-fail-ratio`, `--min-rps`; exit code 1 for a missed threshold, 2 when something crashed |
| `common/seed.py` | the articles a RealWorld run needs before it starts; a failed seed stops the run with exit code 1 |
| `common/debug.py` | debug mode (`DEBUG_MODE`): every request and journey decision, per simulated user |

The RealWorld journey: log in → global feed → open an article → read its comments → maybe favourite it, follow the author, comment → maybe publish → followed feed. It seeds articles in `test_start` (like k6's `setup()`) and prints a funnel at the end. Request bodies come from the same generated models and builders as the functional tests.

Its mix is set with custom Locust options, which also show in the web UI: `--seed-articles` (20), `--feed-pages-max` (2), `--favorite-chance` (0.3), `--follow-chance` (0.2), `--comment-chance` (0.25), `--publish-chance` (0.1). Each one can also be set as an env var, e.g. `LOCUST_COMMENT_CHANCE`.

### Shapes

Pick a shape by passing its file after the locustfile: `-f perf/locustfiles/realworld.py,perf/shapes/stress.py`. `--base-users` is the normal load (1x, default 20) and `-t` the length of the whole run; a shape's stages are multiples and shares of them. A shape ignores `-u`.

| Shape | Stages | Thresholds checked on |
|---|---|---|
| `load.py` (default 1m) | ramp up to 1x, hold, ramp down | the whole run |
| `stress.py` (default 4m) | 1x, 2x, 3x, 4x, back to 1x ("recovery") | the recovery stage: slow at 4x is expected, still slow afterwards is a bug |

Both print a table per stage (users, requests, rps, p95, p99, failures) and the **breaking point**: the first stage that missed a threshold. Without a shape file, Locust's own `-u -r -t` apply.

```powershell
uv run locust -f perf/locustfiles/realworld.py,perf/shapes/stress.py --base-users 20 --headless --p95-ms 500 --max-fail-ratio 0.01

# perf-lab: the latency is injected, so the right answer is known in advance
uv run locust -f perf/locustfiles/perflab.py --headless -u 50 -r 10 -t 30s --p95-ms 400

# web UI with live charts: drop --headless and open http://localhost:8089
```

Each user class sets its local `host`; pass `--host` to aim elsewhere.

### Exit codes

| Code | Means |
|---|---|
| 0 | every threshold passed |
| 1 | a threshold failed, or the run stopped early (a failed seed, a stress run that never reached recovery) |
| 2 | something crashed: a task raised (a `KeyError` on an unexpected response, a bug), or an event listener or one of Locust's own greenlets (stats printer, CSV writer) had an unhandled exception |

A crash outranks a passing gate: Locust counts crashed iterations in its Exceptions table but keeps running, so a journey that breaks right after log-in would otherwise pass on the few fast requests it did send.

### Debug mode

Set `DEBUG_MODE=true` in `.env` (see `.env.example`) or the environment, and every simulated user's requests and decisions are logged, with the user's name on each line:

```
[Reader-1] POST articles:favorite -> 200 in 52 ms
[Reader-1] doesn't follow seed_4f0b1abd: not this time
[Reader-1] skips the followed feed: follows nobody yet
```

A failed request also logs the start of its body. A crash logs the user's last request, whose response usually explains it. The output is meant for a few users; above 5 it warns. To follow exactly one user, run the locustfile as a script: `uv run python perf/locustfiles/realworld.py` runs one `Reader` in-process (Locust's `run_single_user`), where VS Code breakpoints work too.

Stress result (20 users = 1x, 4 backend workers):

```
stage        users  requests     rps   p95 ms   p99 ms  fail %
1x              20       504    41.7      513     1070   0.00%
2x              40      1347    74.7      793     1496   0.00%
3x              60      1840   102.0     1082     1792   0.00%
4x              80      2006   111.1     1842     2798   0.00%
recovery        20       895    49.4      309      601   0.00%
```

Throughput levels off at about 100 requests/s from 3x on while p95 keeps climbing: the bcrypt-bound log-in caps it. The system recovers fully at 1x.

Coming from k6:

| k6 | Locust, here |
|---|---|
| `export default function` | `@task` methods on a `FastHttpUser` class |
| `scenarios` with `ramping-vus` `stages` | a `LoadTestShape` class: `perf/shapes/` |
| per-VU setup, `setup()` | `on_start`, an `events.test_start` listener |
| `check()` | `catch_response=True` and `r.failure("...")` |
| request tags | `name="articles:open"` |
| `__ENV` options | custom options (`events.init_command_line_parser`), also read from `LOCUST_*` env vars |
| custom Counters | a `Counter` plus an `events.quitting` listener |
| `thresholds` | `perf/common/thresholds.py` |

## Jenkins

Jenkins needs a GitHub token to scan the repo and report results to pull requests. Create a fine-grained token for this repository only, with **Contents: read**, **Pull requests: read** and **Commit statuses: read and write**, and put it in `jenkins/.env` (gitignored):

```powershell
Set-Content jenkins/.env "GITHUB_TOKEN=github_pat_..."
docker compose -f jenkins/docker-compose.yml up -d --build
```

Open http://localhost:8080 and log in as `admin` / `admin` (a local instance only). The `Python-tests` multibranch job is created from `jenkins/casc.yaml`. Jenkins runs on localhost, so GitHub webhooks can't reach it; instead it scans GitHub every 5 minutes. It builds each pull request merged into its target branch, plus branches without a PR, and reports pass or fail on the PR. **Scan Multibranch Pipeline Now** starts a scan at once, and **Build with Parameters** on a branch or PR runs it again with other options.

Pipeline:

1. **Setup:** clone the apps, `uv sync --frozen`, generate the models, install Chromium.
2. **Library:** this repo's own code, before any app is started: Ruff over all of the Python, pyright over `src/qa` and `perf`, then the testing library's tests (`tests/library`).
3. **Start apps:** a Docker network and Compose project for this build only, with no host ports.
4. **Smoke:** the API contract (see [Smoke](#smoke-the-api-contract)). `SUITE=smoke` stops after this stage.
5. **Component**, then **E2E**: parallel API and UI branches.
6. **Performance:** the RealWorld journey and perf-lab with the `PERF_SCENARIO` you picked (`load` or `stress`), in an environment of its own: the functional stack is removed with its data, and a fresh backend, database and perf-lab start without the frontend, so the functional tests' leftovers can't change the timings. Builds of other branches can still run on the same host at the same time. A missed threshold fails the build.
7. **post:** JUnit results with Jira properties, `*-jira.json` per folder, HTML test and load reports, artifacts, teardown.

A failed test fails the build (red). The library tests and Smoke are gates: a failure there also stops the build, because nothing after them could be trusted. Lint findings, type errors, and failures in Component and E2E, turn the stage red and the build goes on, so one run still reports every stage. Each lint finding also shows in the test results as a failed test case.

## Roadmap

The `TODO` comments in the code list the next steps:

- the e2e social and reader paths (`tests/e2e/api/`), and the new-user UI path (`tests/e2e/ui/`): `RegisterPage` and `SettingsPage` exist, it still needs an `ArticlePage`
- the upload step in `src/qa/reporting/jira.py` (Xray import API)
- a `spike` scenario, and a nightly `triggers { cron('H 2 * * *') }` stress build
