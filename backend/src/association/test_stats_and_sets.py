import math
import numpy as np
import pytest

from mutatis_mutandis.association.stats import (
    InconsistentCounts, association_stats, benjamini_hochberg,
)
from mutatis_mutandis.association.concept_sets import (
    ConceptSet, from_canonical_rule, validate_disjoint,
)


def test_independence_gives_zero_g2():
    r = association_stats(a=10, n1=100, K=100, N=1000)   # expected = 10
    assert r["g2"] == pytest.approx(0, abs=1e-9)
    assert r["p_value"] == pytest.approx(1.0)
    assert r["pmi"] == pytest.approx(0.0)


def test_attraction():
    r = association_stats(a=50, n1=1000, K=100, N=100000)
    assert r["direction"] == 1 and r["g2"] > 100 and r["p_value"] < 1e-10
    assert r["pmi"] == pytest.approx(math.log2(50 * 100000 / (1000 * 100)))


def test_repulsion_has_zero_ppmi():
    r = association_stats(a=1, n1=1000, K=1000, N=10000)
    assert r["direction"] == -1 and r["ppmi"] == 0.0


def test_degenerate_and_inconsistent():
    assert association_stats(0, 0, 5, 100) is None
    with pytest.raises(InconsistentCounts):
        association_stats(a=6, n1=100, K=5, N=1000)


def test_bh():
    q = benjamini_hochberg(np.array([0.01, 0.04, 0.03, 0.005]))
    assert q == pytest.approx([0.02, 0.04, 0.04, 0.02])


def test_canonical_rule_and_overlap():
    cs = from_canonical_rule("WHITE", {"forms": {"White", "whyte", "whiten"},
                                       "false_positives": {"whiten"}})
    assert cs.members == frozenset({"white", "whyte"})
    assert "whiten" in cs.rejected
    other = ConceptSet(name="HAIR", members=frozenset({"hair", "whyte"}))
    with pytest.raises(ValueError):
        validate_disjoint([cs, other])


def test_hash_ignores_annotations():
    a = ConceptSet(name="X", members=frozenset({"a"}), annotations={"n": 1})
    b = ConceptSet(name="X", members=frozenset({"a"}), annotations={"n": 2})
    assert a.compute_hash() == b.compute_hash()
