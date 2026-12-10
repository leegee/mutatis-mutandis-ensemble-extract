"""Adapters for the project's existing PassageSearchService."""
from __future__ import annotations

from typing import Protocol


class Retriever(Protocol):
    def search(self, query: str, *, limit: int, start_year: int, end_year: int, scale: str) -> list[dict]: ...


class MacBERThRetriever:
    """Thin adapter around mutatis_mutandis.fast_api.service.PassageSearchService."""
    def __init__(self, service, *, representation: str = "l8"):
        self.service = service
        self.representation = representation

    def describe(self) -> dict:
        return {
            "name": "MacBERTh",
            "adapter": "mutatis_mutandis.fast_api.service.PassageSearchService",
            "representation": self.representation,
            "exact": True,
            "negative_ids": [],
        }

    def search(self, query: str, *, limit: int = 30, start_year: int = 0,
               end_year: int = 9999, scale: str) -> list[dict]:
        # Import lazily so retrieval_eval remains independent of the application.
        from mutatis_mutandis.fast_api.service import SearchParams
        outcome = self.service.search(SearchParams(
            query=query,
            representation=self.representation,
            start_year=start_year,
            end_year=end_year,
            limit=limit,
            include_text=True,
            scale=scale,
            exact=True,
        ))
        return outcome.results


class BM25Retriever:
    def __init__(self, index):
        self.index = index

    def describe(self) -> dict:
        return self.index.describe()

    def search(self, query: str, *, limit: int = 30, start_year: int = 0,
               end_year: int = 9999, scale: str) -> list[dict]:
        return self.index.search(query, limit=limit, start_year=start_year,
                                 end_year=end_year, scale=scale)


class PhraseSearchRetriever:
    """Optional diagnostic only: phrase spans are not canonical passage IDs."""
    def __init__(self, service, *, window_tokens: int = 40):
        self.service, self.window_tokens = service, window_tokens

    def describe(self) -> dict:
        return {
            "name": "PostgreSQL exact phrase search",
            "adapter": "PassageSearchService.text_search",
            "window_tokens": self.window_tokens,
            "identity_warning": "query-specific spans; not canonical passage IDs",
        }

    def search(self, query: str, *, limit: int = 30, start_year: int = 0,
               end_year: int = 9999, scale: str | None = None) -> list[dict]:
        if scale is not None:
            raise ValueError("phrase search has no passage-scale filter; evaluate separately")
        from mutatis_mutandis.fast_api.service import TextSearchParams
        return self.service.text_search(TextSearchParams(
            query=query, start_year=start_year, end_year=end_year,
            limit=limit, window_tokens=self.window_tokens,
        )).results
