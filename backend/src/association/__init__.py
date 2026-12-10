"""
mutatis_mutandis.association - concept-set association discovery
(BERT-based extension of Linguistic DNA).

    concept_sets  researcher-defined, versioned concept sets
    stats         PMI / PPMI / G2 / Benjamini-Hochberg
    baseline      per-bin eligible-token counts (the contingency-table baseline)
    counting      SQL pipeline: members -> anchors -> merged context spans -> counts
    run           orchestration + Postgres output
    cli           python -m mutatis_mutandis.association.cli --help
"""
