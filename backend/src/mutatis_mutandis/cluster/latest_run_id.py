from mutatis_mutandis.lib.corpus_db import get_connection

def latest_run_id() -> str:
    conn = get_connection(application_name="visualise-target-clusters")
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT run_id FROM target_projection_run "
                "ORDER BY created_at DESC LIMIT 1"
            )
            row = cur.fetchone()
    finally:
        conn.close()
    if not row:
        raise SystemExit("No runs found in target_projection_run")
    return row[0]
