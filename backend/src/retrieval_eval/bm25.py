"""Small, transparent in-memory BM25 index for canonical passage collections."""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Iterable, Callable

from .provenance import content_hash

# Unicode letters/numbers; retain internal apostrophes. No stemming,
# spelling normalisation, lemmatisation or accent folding by default.
_TOKEN_RE = re.compile(r"[^\W_]+(?:['’][^\W_]+)*", re.UNICODE)


def default_tokenize(text: str) -> list[str]:
    return [m.group(0).casefold() for m in _TOKEN_RE.finditer(text)]


@dataclass(frozen=True)
class PassageDocument:
    passage_id: str
    text: str
    corpus: str = ""
    doc_id: str = ""
    pub_year: int | None = None
    scale: str = ""
    metadata: dict = field(default_factory=dict, compare=False)


class BM25Index:
    """BM25Okapi-style scoring with configurable k1 and b.

    Build one index per passage scale. Documents are immutable after build;
    recreate the index when the source collection changes.
    """
    def __init__(self, documents: Iterable[PassageDocument], *, k1: float = 1.5, b: float = 0.75,
                 tokenizer: Callable[[str], list[str]] = default_tokenize,
                 tokenizer_id: str | None = None):
        if k1 <= 0:
            raise ValueError("k1 must be > 0")
        if not 0 <= b <= 1:
            raise ValueError("b must be between 0 and 1")
        self.k1, self.b, self.tokenizer = float(k1), float(b), tokenizer
        self.tokenizer_id = tokenizer_id or f"{tokenizer.__module__}.{getattr(tokenizer, '__qualname__', tokenizer.__class__.__name__)}"
        self.documents: dict[str, PassageDocument] = {}
        self.term_freqs: dict[str, Counter] = {}
        self.doc_freqs: Counter = Counter()
        self.inverted: dict[str, list[str]] = defaultdict(list)
        self.lengths: dict[str, int] = {}
        total_length = 0
        for doc in documents:
            if doc.passage_id in self.documents:
                raise ValueError(f"duplicate passage_id: {doc.passage_id}")
            tokens = tokenizer(doc.text)
            tf = Counter(tokens)
            self.documents[doc.passage_id] = doc
            self.term_freqs[doc.passage_id] = tf
            self.lengths[doc.passage_id] = len(tokens)
            total_length += len(tokens)
            for term in tf:
                self.doc_freqs[term] += 1
                self.inverted[term].append(doc.passage_id)
        self.n = len(self.documents)
        self.avgdl = total_length / self.n if self.n else 0.0
        # Fingerprint includes the exact passage texts and fields used for
        # filtering, plus the tokenisation/scoring configuration.
        self.corpus_fingerprint = content_hash([
            {
                "passage_id": pid,
                "text_hash": content_hash(doc.text),
                "corpus": doc.corpus,
                "doc_id": doc.doc_id,
                "pub_year": doc.pub_year,
                "scale": doc.scale,
                "metadata": doc.metadata,
            }
            for pid, doc in sorted(self.documents.items())
        ])
        self.fingerprint = content_hash({
            "corpus_fingerprint": self.corpus_fingerprint,
            "k1": self.k1, "b": self.b, "tokenizer": self.tokenizer_id,
        })


    def inspect_query(self, query: str) -> dict:
        terms = self.tokenizer(query)
        return {
            "query": query,
            "tokens": terms,
            "terms": [
                {
                    "term": term,
                    "document_frequency": self.doc_freqs.get(term, 0),
                    "in_vocabulary": term in self.doc_freqs,
                }
                for term in dict.fromkeys(terms)
            ],
        }


    def describe(self) -> dict:
        """Return reproducibility metadata for reports and experiment logs."""
        return {
            "name": "BM25",
            "implementation": "retrieval_eval.BM25Index",
            "k1": self.k1,
            "b": self.b,
            "tokenizer": self.tokenizer_id,
            "document_count": self.n,
            "average_document_length": self.avgdl,
            "vocabulary_size": len(self.doc_freqs),
            "corpus_fingerprint": self.corpus_fingerprint,
            "index_fingerprint": self.fingerprint,
        }

    def search(self, query: str, *, limit: int = 30, start_year: int | None = None,
               end_year: int | None = None, scale: str | None = None) -> list[dict]:
        if limit < 1:
            raise ValueError("limit must be >= 1")
        terms = self.tokenizer(query)
        if not terms or not self.n:
            return []
        scores: Counter = Counter()
        for term in set(terms):
            df = self.doc_freqs.get(term, 0)
            if not df:
                continue
            # Positive Robertson/Sparck Jones IDF.
            idf = math.log1p((self.n - df + 0.5) / (df + 0.5))
            for pid in self.inverted[term]:
                doc = self.documents[pid]
                if start_year is not None and (doc.pub_year is None or doc.pub_year < start_year):
                    continue
                if end_year is not None and (doc.pub_year is None or doc.pub_year > end_year):
                    continue
                if scale is not None and doc.scale != scale:
                    continue
                tf = self.term_freqs[pid][term]
                dl = self.lengths[pid]
                denom = tf + self.k1 * (1 - self.b + self.b * dl / (self.avgdl or 1.0))
                scores[pid] += idf * tf * (self.k1 + 1) / denom
        ordered = sorted(scores.items(), key=lambda x: (-x[1], x[0]))[:limit]
        results = []
        for rank, (pid, score) in enumerate(ordered, 1):
            doc = self.documents[pid]
            results.append({
                "rank": rank, "passage_id": pid, "score": float(score),
                "corpus": doc.corpus, "doc_id": doc.doc_id,
                "pub_year": doc.pub_year, "scale": doc.scale,
                "text": doc.text, **doc.metadata,
            })
        return results
