"""Reviews submitted as Query before questions replaced it (issue 597).

No new review is submitted as a query: the API refuses it with
``REVIEW_DECISION_RETIRED``. Old ones stay stored, readable and decidable,
so the tests and fixtures that build such a review still need one. They
submit it with ``legacy_query``, which no route passes: the service
directly, or a route call inside ``legacy_queries()``.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from unittest import mock

from ontotator.application.translation_reviews import TranslationReviewService


@contextmanager
def legacy_queries(enabled: bool = True) -> Iterator[None]:
    """While it lasts, a submit of a query review is taken as an old one."""
    if not enabled:
        yield
        return
    original = TranslationReviewService.submit

    def submit(self: TranslationReviewService, *args: Any, **kwargs: Any) -> Any:
        kwargs.setdefault("legacy_query", True)
        return original(self, *args, **kwargs)

    with mock.patch.object(TranslationReviewService, "submit", submit):
        yield
