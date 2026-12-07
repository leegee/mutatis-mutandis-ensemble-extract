
2026-11-03:

Run from `$PROJ_ROOT/backend`.

To force-clear remote storage,

    python -m mutatis_mutandis.lib.corpus_storage reset-outputs

```bash
$ python src/mutatis_mutandis/ingest/ingest.py --file enoch_charles_1917.xml --corpus misc
2026-10-28 08:48:08 [tier0] Process misc from G:\corpus\misc
2026-10-28 08:48:08 [tier0] Input directory: G:\corpus\misc
2026-10-28 08:48:08 [tier0] Found 1 XML files
2026-10-28 08:48:08 [tier0] Example: G:\corpus\misc\enoch_charles_1917.xml
2026-10-28 08:48:08 [tier0 worker 12496] received 1 misc files
2026-10-28 08:48:08 [tier0] enoch_charles_1917: year 1917 taken from publicationStmt (no usable imprint date)
2026-10-28 08:48:09 [tier0 worker 12496] finished: 1 docs processed

$ python src/mutatis_mutandis/ingest/embed/10_export_full_text.py           --force-doc-id enoch_charles_1917
# python src/mutatis_mutandis/ingest/embed/10_export_passage_windows.py.py  --force-doc-id enoch_charles_1917
# And/Or src/mutatis_mutandis/ingest/embed/11_export_tiny_target_windows.py --force-doc-id enoch_charles_1917
2026-10-28 08:48:27 Force mode: exporting ONLY doc_ids ['enoch_charles_1917'] (ignoring Lance, existing shards, and CORPUS_SQL); first new shard is 00000
...
2026-10-28 08:48:27 Done: exported 1 documents

# Run on Colab `src/mutatis_mutandis/ingest/embed/20_colab_embed_ensemble.py` the continue here:

$ python src/mutatis_mutandis/ingest/embed/30_import_parquet_to_lance.py
2026-10-28 08:51:20 [passages] Lance root: D:\src\mutatis-mutandis\out\indexes\lance_albinism
2026-10-28 08:51:20 [passages] found 1 shard(s)
...
2026-10-28 08:51:23 [passages] complete: passages read=158, new vector rows=474
2026-10-28 08:51:23 [passages] table passage_l8__macberth__1900_1949: 781 rows
2026-10-28 08:51:23 [passages] table passage_last__macberth__1900_1949: 781 rows
2026-10-28 08:51:23 [passages] table passage_mean4__macberth__1900_1949: 781 rows
```

See also `31_import_tiny_targets_to_lance.py` - import per-occurrence target/context vectors (`21_colab_embed_tiny_targets.py` output) into Lance.
