"""association/schema.py - Postgres tables. Idempotent."""

DDL_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS assoc_concept_set (
        id            serial PRIMARY KEY,
        name          text NOT NULL,
        version       int  NOT NULL,
        content_hash  text NOT NULL,
        seed_terms    jsonb NOT NULL DEFAULT '[]',
        members       jsonb NOT NULL,
        rejected      jsonb NOT NULL DEFAULT '[]',
        candidates    jsonb NOT NULL DEFAULT '[]',
        model         jsonb NOT NULL DEFAULT '{}',
        annotations   jsonb NOT NULL DEFAULT '{}',
        created_at    timestamptz NOT NULL DEFAULT now(),
        UNIQUE (name, version)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS assoc_baseline (
        baseline_id  serial PRIMARY KEY,
        name         text NOT NULL UNIQUE,
        base_bin     int  NOT NULL,
        scope        jsonb NOT NULL,
        stop_hash    text NOT NULL,
        created_at   timestamptz NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS assoc_baseline_vocab (
        baseline_id int  NOT NULL REFERENCES assoc_baseline ON DELETE CASCADE,
        bin_start   int  NOT NULL,
        tok         text NOT NULL,
        n           bigint NOT NULL,
        PRIMARY KEY (baseline_id, tok, bin_start)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS assoc_baseline_total (
        baseline_id int NOT NULL REFERENCES assoc_baseline ON DELETE CASCADE,
        bin_start   int NOT NULL,
        n           bigint NOT NULL,
        PRIMARY KEY (baseline_id, bin_start)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS assoc_run (
        run_id       text PRIMARY KEY,
        label        text,
        created_at   timestamptz NOT NULL DEFAULT now(),
        concept_sets jsonb NOT NULL,
        window_spec  text  NOT NULL,
        bin_years    int,
        baseline_id  int REFERENCES assoc_baseline,
        params       jsonb NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS assoc_run_bin (
        run_id          text NOT NULL REFERENCES assoc_run ON DELETE CASCADE,
        bin_start       int,
        n_contexts      bigint,
        n_docs          bigint,
        context_tokens  bigint,
        baseline_tokens bigint,
        n_tested        int,
        n_untestable    int,
        n_inconsistent  int
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS assoc_result (
        id              bigserial PRIMARY KEY,
        run_id          text NOT NULL REFERENCES assoc_run ON DELETE CASCADE,
        bin_start       int,
        word            text NOT NULL,
        count           bigint NOT NULL,
        n_docs          int,
        n_contexts      int,
        context_tokens  bigint,
        baseline_count  bigint,
        baseline_tokens bigint,
        expected        double precision,
        pmi             double precision,
        ppmi            double precision,
        g2              double precision,
        p_value         double precision,
        q_value         double precision,
        direction       smallint
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_assoc_result_run_bin_q ON assoc_result (run_id, bin_start, q_value)",
    "CREATE INDEX IF NOT EXISTS idx_assoc_result_run_word ON assoc_result (run_id, word)",
    """
    CREATE TABLE IF NOT EXISTS assoc_context (
        run_id    text NOT NULL REFERENCES assoc_run ON DELETE CASCADE,
        corpus    text NOT NULL,
        doc_id    text NOT NULL,
        lo        int  NOT NULL,
        hi        int  NOT NULL,
        bin_start int
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_assoc_context_run ON assoc_context (run_id, corpus, doc_id)",
    # migrations for tables created by the first version
    "ALTER TABLE assoc_result ADD COLUMN IF NOT EXISTS count_raw bigint",
    "ALTER TABLE assoc_run_bin ADD COLUMN IF NOT EXISTS n_spans_raw bigint",
    "ALTER TABLE assoc_context ADD COLUMN IF NOT EXISTS span_id bigint",
    "ALTER TABLE assoc_context ADD COLUMN IF NOT EXISTS rep_id bigint",
    "ALTER TABLE assoc_context ADD COLUMN IF NOT EXISTS dup_n int",
]


def init_schema(conn) -> None:
    with conn.cursor() as cur:
        for stmt in DDL_STATEMENTS:
            cur.execute(stmt)
    conn.commit()
