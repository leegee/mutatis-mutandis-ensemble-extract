# Semantic Passage Search Across Historical Texts

<sup>github.com/leegee/mutatis-mutandis-ensemble-extract/blob/main/docs/case_study.md</sup>

**How can historical references be found to the people - like yours truly - who modern clinicians refer to as "albinos", when the term was not coined until at earliest the 1600s?**[^1]

## A research demonstration using contextual embeddings

> [!NOTE]
> This study used the standard off-the-shelf MacBERTh model, not
> the recently continued-pretrained,  domain-adapted version.

### Research problem

How can researchers find historically significant passages when the language used to describe a subject changes over time?

A search for a modern term can be effective when that term was also used in the period of study. It is much less effective when the terminology is recent, when earlier writers described the same phenomena in different language, or when a concept appears indirectly through metaphor, religious imagery or narrative. A lexical search for 'albino' in Medieval English is unlikely to retrieve much useful material. Equally, a search of modern medical literature using the imagery found in scripture is unlikely to be productive, even though the two bodies of literature may describe remarkably similar physical phenomena.

This project explores whether contextual language models can help researchers discover such material. The demonstration uses representations of extreme bodily paleness in literary and religious texts, with the modern term *albino* providing a starting point for investigating earlier descriptions. Disclosure: the author has Oculocutaneous albinism.

The objective is not to diagnose historical figures described as exceptionally pale with albinism but to develop a research instrument that can retrieve potentially relevant passages beyond the limits of exact-word search, while preserving enough textual and bibliographic information for researchers to assess the evidence.

### Worked reverse diachronic example: from a modern medical text to medieval literature

#### Step 1: Begin with modern terminology.

I used the system to search passages from the period 1900-2000 using the query `albino` and the `l8` representation (the eighth layer of the MacBERTh model). The system returned 30 results.

I selected the highest-ranked passage, one from A. J. Psaila’s *Albinism - A Case Report* (1972) that discusses forms of albinism, including a description of partial albinism in which hair is yellow or light brown. This provides a modern medical context from which to explore historical descriptions.

![From an initial search for the term 'albino', find the top result, a 1972 medical text, and select 'find similar'](./albino_1970-2000AD.png)

#### Step 2: Use the passage as a semantic query.

I selected the system’s <i>Find similar</i> function that uses the stored vector representation of the selected passage to retrieve other passages with similar representations.

The search was restricted to the period of interest, 0-1400 AD (where dates are those specified during ingestion, so not necessarily reflective of the dates of composition). The system returned 21 results from the available corpus and date range.

Among the highest-ranked results were passages from very different literary and religious sources.

![Adjust the date range to find historical matches, 0 AD to 1400, and scroll to view references from (translated) Welsh and Judeo-Christian mythology.](./albino_0-1400AD.png)

![Adjust the date range to find historical matches, 0 AD to 1400, and scroll to view references from (translated) Welsh and Judeo-Christian mythology.](./albino_0-1400AD_b.png)

**The English Apocalypse (approximately 1350 in the dataset)**

On result, from the later Wycliffite edition of the Bible, describes the Son of Man, a combination of extraordinary paleness with a striking description of the eyes:

> ... and the heed of hym and hise heeris weren whiyte as whyt wolle and as snow , and the iyen of him as a flawme of fyr ...

For a study of the cultural representation of extreme bodily paleness this is a promising lead. It provides an opportunity to investigate how paleness functions in a theological vision and how such descriptions relate to broader traditions of divine appearance, majesty and otherness.

It is of course not presented as evidence that the figure has albinism in a modern clinical sense &mdash; the value of the retrieval lies in its identification of a historically situated representation worth investigating.

**The Mabinogi: *Pwyll, Prince of Dyfed* (dated approximately 1100 in the dataset)**

Other highly ranked passages come from Will Parker's translations of the Welsh *Mabinogi*:

> The colouring they had was a dazzling bright white and with red ears. As bright was the...

Further results from the same text describe a shining white boar and a woman riding a pale white horse.

These passages are not equivalent to the source vector that describes people with albinism, nor equivalent to the description in *The English Apocalypse*, but they do provide evidence of literary use of conspicuous paleness including its association with unusual or significant beings.

### What the demonstration establishes

The example illustrates a practical form of semantic discovery:

1. Start with a passage that expresses a modern concept.
1. Retrieve semantically similar passages from an earlier period, without requiring the same terminology.
1. Inspect the retrieved texts in their bibliographic and historical context.
1. Evaluate their relevance and develop further questions from the evidence.

The researcher remains responsible for interpretation. The system helps locate material that might otherwise be missed; it does not determine historical meaning or establish conceptual continuity by itself.

The distinction between retrieval and interpretation is central. A passage about divine paleness, an unusually coloured animal and a clinical description of albinism may share features in the model's representation without expressing the same concept, or they may uncover a shared conceptual field as yet unrecognised by a researcher. That relationship is itself a question for analysis.

### Technical approach

The application brings together a document-oriented corpus, overlapping passage extraction, contextual embedding generation, vector indexing and interactive retrieval.

- **Corpus and metadata**: Texts are represented in a PostgreSQL database, with document metadata and token-level information extracted from TEI XML and plain-text sources.
- **Passage construction**: Text is divided into overlapping windows of 40 words, with a 20-word hop. Token offsets and document metadata are retained so retrieved passages can be traced back to their sources.
- **Embeddings**: Passages are encoded using [MacBERTh](https://aclanthology.org/2021.nlp4dh-1.4/), a BERT model developed by Enrique Manjavacas Arevalo and Lauren Fonteyn for historical language. The current demonstration uses 768-dimensional representations derived from the model's eighth hidden layer.
- **Indexing and retrieval**: Passage vectors are stored in Lance, supporting index-based and brute-force vector search alongside chronological filtering and retrieval by an existing passage vector.
- **Application**: A Python retrieval layer is exposed through FastAPI and a command-line interface, with a SolidJS search interface for interactive exploration.

The embedding workflow runs separately in Google Colab, with per-document checkpoints and validation to support resumable processing. The resulting vectors can then be incorporated into the local search index.

The implementation is designed to retain source identity, dates and passage offsets throughout retrieval to allow computational results to be inspected as documentary evidence.

### Discovery through unexpected semantic connections

The semantic proximity observed by the model does not establish historical equivalence, and as with all texts, results must be evaluated in their textual and historical contexts. Yet unexpected matches are not merely false positives. A search initiated with a modern clinical term can retrieve medieval theological descriptions, mythological narratives and literary representations of extraordinary paleness. These may not describe the same phenomenon, but their proximity can expose connections between bodies of material that are conventionally studied separately.

The question of whether these representations are relevant to the historical study of albinism raises a prior problem: how should we define the phenomenon we are trying to find? Modern clinical terminology provides a useful starting point, but it also risks imposing contemporary distinctions and assumptions upon historical observations. Thomas White's[^2] study of the medicalisation of albinism between 1650 and 1914 provides one starting point for investigating this transition. The present demonstration approaches the problem from the other direction: beginning with modern terminology, it uses semantic retrieval to discover earlier descriptions that might otherwise remain outside the scope of a search based on historical terminology. The question is not whether these descriptions constitute retrospective diagnoses, but what they reveal about the historical representation and interpretation of unusual bodily appearance.

The value of the system lies largely in this capacity to generate research leads beyond the vocabulary of the original query. Rather than simply locating known instances of a concept, it can help researchers discover unfamiliar representations, formulate new comparative questions and follow connections across disciplinary boundaries. The resulting hypotheses naturally require close reading and historical verification.

### Limitations and next steps

This is a working proof of concept, not a validated claim that semantic retrieval consistently outperforms conventional search. The example demonstrates that the system can retrieve plausible historical leads from a modern starting passage. It does not yet measure recall, precision or the proportion of results that researchers judge useful.

Several issues require further investigation:

- **Retrieval design:** Different passage lengths, embedding representations and ranking strategies produce materially different results. This can be tested using the three representational forms available (last eight layers, mean of the last four layers, and the final layer alone). The [follow-up project](mutatis-mutandis-ensemble-extract) revives the use of single-word dynamic embeddings explored in the [parent project](https://github.com/leegee/mutatis-mutandis).
- **Evaluation:** The method needs systematic comparison with keyword-based retrieval and assessment of results by a human researcher.

The next stage would be to construct a curated set of relevant and irrelevant passages, compare retrieval methods, examine how results vary across periods and genres, and evaluate performance against simple lexical and lemma-based searches.

To that end, the system could also be extended with models trained on additional historical periods and languages. This would make it possible to investigate related descriptions across linguistic traditions, potentially extending searches from the Middle English Apocalypse to the Greek textual tradition of Revelation, or from Welsh accounts of extraordinary animals to Snorri Sturluson's depiction of Baldr.

### Summary

This project demonstrates an end-to-end research tool for exploring historical texts through contextual semantic search. Its contribution at this stage is a working, inspectable retrieval workflow and a concrete example of how a modern query can lead to relevant material in medieval literature.

The wider methodological question is how computational retrieval can help researchers find evidence when terminology changes, when concepts are expressed indirectly, or when relevant passages do not share obvious keywords. Answering that question requires both technical evaluation and substantive interpretation of the retrieved texts.

More broadly, this approach offers a means of investigating historical concepts without assuming that their constituent vocabulary, or even the concepts  through which they are understood, remain stable over time.

## Notes

[^1]: "The term itself was only invented in modern languages by the Spanish explorer, De Argensola in 1609 in his account of Molucca and the Philippines, although it may ultimately go back as far as Pliny's description of albinos in Albania13." - John L. Hilton. Study Relig. 34 (1) 2021 [doi.org/10.17159/2413-3027/2021/v34n1a1](https://doi.org/10.17159/2413-3027/2021/v34n1a1)

[^2]: Thomas White. _"Their Whiteness Is Not Like Ours": A Social and Cultural History of Albinism and Albino Identities, 1650-1914_. PhD thesis, University of Manchester, 2011.
