# Backend

## Configuration

See [`./src/mutatis_mutandis/lib/corpus_config.py`](./src/mutatis_mutandis/lib/corpus_config.py)

## Corpus Ingestion

See [`./src/mutatis_mutandis/ingest/ingest.py`](./src/mutatis_mutandis/ingest/ingest.py) which both creates the database, ingests texts, and indexes.

## Embeddings

The project expects a local install of the Hugging Face MacBERTh in [`backend/src/lib/macberth-huggingface/`](./src/lib/macberth-huggingface):

```bash
config.json
pytorch_model.bin
README.md
vocab.txt
```

The [`./src/mutatis_mutandis/embed/`](./src/mutatis_mutandis/embed/) directory contains cost-conscious scripts for reading the above database to produce token Parquet shards placed in Hugging Face storage (optionally on Google Drive) for the standalone Google Colab scripts [`embed/2*_colab_embed*.py`](./src/mutatis_mutandis/embed/) which create passage- or token-level MacBERTh embeddings of complete texts or discrete windows, without requiring PostgreSQL or LanceDB.

It (at the time of writing) generates 768-dimensional vectors using layer 8, the final layer, and the mean of the final four layers, dividing text into 40-word windows with a 20-word hop (50% overlap) while preserving document metadata and original token offsets.

Per-document checkpoints, validation, and atomic publication support safe resumption after interruptions. As it is stand-alone, configuration should remain synchronised with lib.corpus_config and lib.macberth, one of the many comporises made in unfunded research. A further script (`30_*.py`) adds those shards to the Lance database reading for searching.

Different window sizes and embedding methods were tried in the main project (`mutatis-mutandis`) where the above configuration has proven suitable (though not necessarily optimal) for the task at hand.

## Semantic Search App

### Backend Layout

| File                                   | Role                                                                                           |
|----------------------------------------|------------------------------------------------------------------------------------------------|
| `embed/`                               | As above |
| `fast_api/core.py`                     | Retrieval primitives: normalise, table selection, stored vectors, search + negative re-ranking |
| `fast_api/texts.py`                    | Batched Postgres lookup (one query for all hits) |
| `fast_api/service.py`                  | `PassageSearchService` + `SearchParams`: shared by CLI and API |
| `fast_api/schemas.py`                  | Pydantic request/response models |
| `fast_api/api.py`                      | FastAPI app |
| `fast_api/cli.py`                      | Command-line front end |
| `fast_api/passages_search.py`          | Optional shim so old `ps.search_passages` imports keep working |

## Status codes

- 200 ok
- 404 unknown `vector_id`
- 422 invalid request (or ambiguous vector)

Skipped negatives are reported in the `warnings` array of a `200` response.

## Tests

    pytest ./src/mutatis_mutandis/*test*

## Frontend

See [`../frontend/README.md`](../frontend/README.md).