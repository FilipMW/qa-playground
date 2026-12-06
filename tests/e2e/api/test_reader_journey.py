"""E2E: the reader journey that perf/locustfiles/realworld.py runs under load, checked for correctness.

The load test only checks status codes, because checking every response in detail costs load
generator CPU. This test walks the same path once and checks the content of every step.

TODO, with a reader from api_factory and an author who has published an article:
  1. log in (ConduitApi.login) and use the returned token
  2. the global list contains the article (find it with ?author=, not by paging: see the
     oldest-first bug)
  3. open it by slug: title, body and author match what was published
  4. read its comments: empty
  5. favourite it, follow the author, comment: each response reflects the change
  6. the reader's feed now contains the article
"""
