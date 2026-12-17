# Clustering Experiments

## 1. What is the objective?

We already compute NMI against form, document, corpus, decade and route, which says what clusters avoid, but not whether they're right. Hand-label 200 to 300 random passages for the distinction we care about (use or sense), then score each variant with ARI or purity against that set, and the parameter changes (below) stop being guesswork. Try reruns with 3 or more seeds and measure ARI between runs. As UMAP plus HDBSCAN can be unstable, and clusters that don't survive reseeding shouldn't be interpreted.

## 2. Clean the input data

Remove near-duplicates.

Try a per-document cap.

## 3. Be careful with --centre form.

Centring by surface form removes the spelling effect, but also sense difference. Compare against global and none using the gold set from point 1. Similarly, compare target against diff (target plus context): target vectors tend to carry sense, context vectors carry topic, and which one you want depends on the question.

## 4. Use the hierarchy rather than one flat cut

eom tends to give a few big, mixed clusters plus lots of noise. Try `--selection leaf` and a small `cluster_selection_epsilon`.

Better, explore the HDBSCAN condensed tree at several granularities. Keep coarse clusters where they're coherent and split only where the gold set says splitting helps.

Try exploring with noise points assigned to their nearest cluster using `all_points_membership_vectors`. A noise rate that high often hides real, sparse uses.

## 5. Consider label-then-propagate instead of purely unsupervised clustering.

Try using LLM to propose a small set of senses or uses from a random sample of passages (not just the nearest-to-centre ones, which flatter clusters), then classify every passage against that scheme, using either a cheap LLM pass or a kNN or logistic-regression classifier on the embeddings, trained on the LLM-labelled sample.

## Try different layers

* Compare layers (6 to 9, or mean4). NB mid layers usually suit sense and use best.

## c-TF-IDF cf BERTopic

* Add c-TF-IDF keywords per cluster (as BERTopic does) to the labelling prompt. They give the LLM a more objective signal than eight exemplars.

* * Concatenate all the passages in a cluster into one big "document", so you have one document per cluster rather than one per passage.
* * For each word t in cluster c, compute: `score(t, c) = tf(t, c) × log(1 + A / f(t))` where `tf(t, c)` is how often the word appears in that cluster (normalised by cluster length), `f(t)` is its frequency across all clusters, and `A` is the average number of words per cluster. The highest-scoring words are the cluster's keywords. Words common everywhere ("the", "and") are down-weighted. Words frequent in this cluster but rare elsewhere rank high.
* * The result is a short list of words per cluster that are objectively distinctive. That differs from eyeballing the eight passages nearest the centre, which can mislead.

```python

import numpy as np
from sklearn.feature_extraction.text import CountVectorizer

def ctfidf_keywords(passages, labels, top_k=10, stop_words=None):
    """passages: list[str] with the hit word removed; labels: cluster per passage."""
    labels = np.asarray(labels)
    clusters = sorted(c for c in set(labels.tolist()) if c >= 0)

    # one concatenated document per cluster
    docs = [" ".join(p for p, l in zip(passages, labels) if l == c) for c in clusters]

    cv = CountVectorizer(stop_words=stop_words, min_df=2)
    counts = cv.fit_transform(docs).toarray().astype(float)     # clusters x terms
    vocab = np.array(cv.get_feature_names_out())

    tf = counts / counts.sum(axis=1, keepdims=True)             # normalise per cluster
    A = counts.sum() / len(clusters)                            # avg words per cluster
    idf = np.log(1 + A / counts.sum(axis=0))                    # rarity across clusters
    scores = tf * idf

    return {
        c: vocab[np.argsort(scores[i])[::-1][:top_k]].tolist()
        for i, c in enumerate(clusters)
    }
```
