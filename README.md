#### :memo:This repo supersedes [mutatis-mutandis-extract](https://github.com/leegee/mutatis-mutandis-extract) and [mutatis-mutandis](https://github.com/leegee/mutatis-mutandis)

# Semantic Search Across Historical Texts

"We all declare for liberty but in using the same word we do not all mean the same thing"

&mdash; Abraham Lincoln, Address at the Sanitary Fair in Baltimore, Maryland, on April 18, 1864

## Synopsis

From a Postgres database of document metadata and tokens extracted from TEI XML and plain text,
uses various layers of various scales of embeddings created by Manjavacas and Fonteyn's historical BERT model
[MacBERTh](https://aclanthology.org/2021.nlp4dh-1.4/) that are stored in and searched through Lance via a Python
FastAPI/SolidJS application and a LangGraph-based diachronic semantic retrieval pipeline.

LangChain integrations for LLM classification of clustered results is currently peripheral/experimental.

A sample dataset, and indeed Lance indexes, are available upon request.

> [!NOTE]
> [Case study write-up](./docs/case_study.md).

## Motivation

How can historical references be found to the people - like yours truly - who modern clinicians refer to as "albinos," when the term was not coined until at earliest the 1600s?

## Use

### Environment

* `HF_TOKEN` - HuggingFace Token (for transfer to/from Colab)
* `GROQ_API_KEY` - Groq API Key (for optional LLM classification of clustered results)
* `GEMINI_API_KEY` Gemini API key (as Groq)

### Ingestion

To add a doc to the corpus:

```bash
    cd backend
    # Ingest all corpora:
    python src/mutatis_mutandis/ingest/ingest.py
    # Ingest one predefined corpus:
    python src/mutatis_mutandis/ingest/ingest.py --corpus eebo
    # Ingest one document from a predefined corpus:
    python src/mutatis_mutandis/ingest/ingest.py --file temp/enoch_charles_1917.xml --corpus misc

    # Create a package from which Colab can create embeddings of whole documents:
    python src/mutatis_mutandis/embed/passages_1_export_full.py
    # Create a package from which Colab can create embeddings of document fragments that match predefined seed terms:
    python src/mutatis_mutandis/embed/passages_1_export_windows.py

    # Run on Colab passages_2_5_local_reassemble.py

    # Take the Colab embeddings from remote storage into local Lance:
    python src/mutatis_mutandis/embed/passages_3_passages_parquet_to_lance.py
```

#### API/GUI

Both the FastAPI backend dev server and the frontend Vite dev server can be stated from the project root:


[`./start-servers.sh`](]./start-servers.sh)

#### CLI

[`./backend/src/mutatis_mutandis/fast_api/cli.py`](./backend/src/mutatis_mutandis/fast_api/cli.py)

## Other content in this repo

### Experimental Agents

Free LLM show some promise but realistically, decent progress will only be made with a higher token budget.

##### [`src/diachronic_agents/experiments/reverse_albinism.py`](backend/src/diachronic_agents/experiments/reverse_albinism.py)

![backend/src/diachronic_agents/experiments/reverse_albinism.py](./docs/task_reverse_albino.png)

##### [`src/diachronic_agents/experiments/forward_albinism.py`](backend/src/diachronic_agents/experiments/forward_albinism.py)

![backend/src/diachronic_agents/experiments/forward_albinism.py](./docs/task_forward_albino.png)

### Clustering Experiment

Labels come from Groq or Gemini, with little effort to optmize the query,  hence the oddly imprecise sense labelling from randomly-sampled members of each cluster.

[Clustering params](./backend/src/mutatis_mutandis/cluster) are also a wip.

![Screenshot of LLM-labelled clusters](./docs/clustering_Screenshot%202026-12-11%20110856.png)

### Extending MacBERTh for Middle English

A work in progress, see [here](./backend/src/train-model/README.md).

### Retreival Evaulation

A work in progress, see [here](./backend/src/retrieval_eval/). Only really useful against the fully embedded corpus, rather than the test embeddings selected by lexical search.

### Linguistic DNA

A work in progress [here](./backend/src/association/) to roughly combine my earlier experiments with locating and tracing *symmetrische Gegenbegriffe* using dynamic embeddings[^1] with the methodology of [Linguistic DNA](https://www.linguisticdna.org/).

[^1]: ("The Historical-Political Semantics of Asymmetric Counterconcepts" in *Futures Past: On the Semantics of Historical Time.* MIT Press, 1988, pp. ⁠ 159–197)

## History

[Early versions](https://github.com/leegee/mutatis-mutandis) used FastText for economy, sampling co-occurring terms, after which MacBERTh was adopted along with FAISS for kNN. After that, Parquet/Disk ANN was passed through (buggy and unmaintained (the Rust port still [lacks Python bindings](https://github.com/microsoft/DiskANN/issues/841)) to reach the current version, in Lance. Although the index is not very good, current data loads allow brute-force scanning. Both are available via the API, in the CLI and GUI.

## Licence

Copyright (C) Lee Goddard 2024-26. All rights reserved.


