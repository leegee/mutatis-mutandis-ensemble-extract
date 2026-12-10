"""
association/concept_sets.py - researcher-defined concept sets as versioned objects.

A set is immutable once saved. Saving changed content creates version n+1;
saving identical content returns the existing latest version.

The content hash covers members, rejected, seed_terms and model/embedding
parameters. Candidates and annotations are provenance, not identity: editing a
note does not create a new version.
"""

from __future__ import annotations

import hashlib
import json
import unicodedata
from dataclasses import dataclass, field, replace


def norm_form(s: str) -> str:
    return unicodedata.normalize("NFC", s).strip().lower()


@dataclass(frozen=True, eq=False)
class ConceptSet:
    name: str
    members: frozenset[str]
    seed_terms: tuple[str, ...] = ()
    rejected: frozenset[str] = frozenset()
    candidates: tuple[dict, ...] = ()      # [{"form":..., "similarity":..., "rank":..., "accepted":...}]
    model: dict = field(default_factory=dict)   # model, version, layer, top_k, threshold, ...
    annotations: dict = field(default_factory=dict)
    version: int | None = None
    content_hash: str | None = None

    def __post_init__(self):
        object.__setattr__(self, "members", frozenset(norm_form(m) for m in self.members))
        object.__setattr__(self, "rejected", frozenset(norm_form(m) for m in self.rejected))
        both = self.members & self.rejected
        if both:
            raise ValueError(f"{self.name}: forms both accepted and rejected: {sorted(both)}")
        if not self.members:
            raise ValueError(f"{self.name}: concept set has no members")

    def compute_hash(self) -> str:
        payload = {
            "members": sorted(self.members),
            "rejected": sorted(self.rejected),
            "seed_terms": list(self.seed_terms),
            "model": self.model,
        }
        blob = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()

    def snapshot(self) -> dict:
        """What a run stores so it stays reproducible."""
        return {
            "name": self.name,
            "version": self.version,
            "content_hash": self.content_hash,
            "members": sorted(self.members),
        }


def from_canonical_rule(name: str, rule: dict) -> ConceptSet:
    """
    Build a set from a CanonicalRule (lib/cannonical_rules.py).
    members = forms - false_positives. `expected` is kept as an annotation
    (a ready-made gold list of collocates for evaluation), not used as membership.
    """
    forms = {norm_form(f) for f in rule.get("forms", ())}
    false_pos = {norm_form(f) for f in rule.get("false_positives", ())}
    annotations = {}
    if rule.get("expected"):
        annotations["expected"] = sorted(norm_form(f) for f in rule["expected"])
    return ConceptSet(
        name=name,
        members=frozenset(forms - false_pos),
        rejected=frozenset(false_pos),
        model={"source": "canonical_rules"},
        annotations=annotations,
    )


def validate_disjoint(sets: list[ConceptSet]) -> None:
    seen: dict[str, str] = {}
    clashes = []
    for cs in sets:
        for form in cs.members:
            if form in seen and seen[form] != cs.name:
                clashes.append((form, seen[form], cs.name))
            seen[form] = cs.name
    if clashes:
        shown = "; ".join(f"{f!r} in {a} and {b}" for f, a, b in clashes[:10])
        raise ValueError(f"Concept sets overlap ({len(clashes)} forms): {shown}")


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------

def _row_to_set(row) -> ConceptSet:
    (name, version, chash, seeds, members, rejected, candidates, model, annotations) = row
    return ConceptSet(
        name=name,
        version=version,
        content_hash=chash,
        seed_terms=tuple(seeds or ()),
        members=frozenset(members or ()),
        rejected=frozenset(rejected or ()),
        candidates=tuple(candidates or ()),
        model=model or {},
        annotations=annotations or {},
    )


_COLS = ("name, version, content_hash, seed_terms, members, rejected, "
         "candidates, model, annotations")


def save_concept_set(conn, cs: ConceptSet) -> ConceptSet:
    from psycopg.types.json import Jsonb

    chash = cs.compute_hash()
    with conn.cursor() as cur:
        cur.execute(
            f"SELECT {_COLS} FROM assoc_concept_set WHERE name = %s ORDER BY version DESC LIMIT 1",
            (cs.name,),
        )
        row = cur.fetchone()
        if row and row[2] == chash:
            return _row_to_set(row)

        version = (row[1] + 1) if row else 1
        cur.execute(
            """
            INSERT INTO assoc_concept_set
              (name, version, content_hash, seed_terms, members, rejected,
               candidates, model, annotations)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                cs.name, version, chash,
                Jsonb(list(cs.seed_terms)),
                Jsonb(sorted(cs.members)),
                Jsonb(sorted(cs.rejected)),
                Jsonb(list(cs.candidates)),
                Jsonb(cs.model),
                Jsonb(cs.annotations),
            ),
        )
    conn.commit()
    return replace(cs, version=version, content_hash=chash)


def load_concept_set(conn, name: str, version: int | None = None) -> ConceptSet:
    with conn.cursor() as cur:
        if version is None:
            cur.execute(
                f"SELECT {_COLS} FROM assoc_concept_set WHERE name = %s ORDER BY version DESC LIMIT 1",
                (name,),
            )
        else:
            cur.execute(
                f"SELECT {_COLS} FROM assoc_concept_set WHERE name = %s AND version = %s",
                (name, version),
            )
        row = cur.fetchone()
    if row is None:
        with conn.cursor() as cur:
            cur.execute("SELECT name, max(version), count(*) FROM assoc_concept_set GROUP BY name ORDER BY name")
            known = ", ".join(f"{n} (v{v})" for n, v, _ in cur.fetchall()) or "none"
        raise SystemExit(
            f"No concept set {name!r}" + (f" v{version}" if version else "")
            + f". Saved sets: {known}. Define one with the `add-set` command."
        )
    return _row_to_set(row)


def list_concept_sets(conn) -> list[tuple]:
    """[(name, latest_version, n_members, created_at)]"""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT DISTINCT ON (name) name, version, jsonb_array_length(members), created_at
            FROM assoc_concept_set ORDER BY name, version DESC
            """
        )
        return cur.fetchall()
