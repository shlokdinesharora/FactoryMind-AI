# FactoryMind AI — Comparative Experiments

## 1. Objective

Several experiments were conducted to improve the reliability of FactoryMind AI, particularly citation relevance and multi-document answer synthesis.

The objective was to identify improvements without introducing unnecessary architectural complexity, additional generation calls or regressions in answer correctness.

The Phi-SourceID-V3 implementation served as the reference baseline.

## 2. Reference Baseline

The original baseline was evaluated using 20 synthetic PDF documents containing 140 indexed chunks.

| Metric | Baseline |
|---|---:|
| Answer correctness | 96.67% |
| Document-level retrieval hit rate@5 | 100% |
| Citation accuracy | 89.80% |
| Unknown-question refusals | 4/4 |
| Multi-document accuracy | 75% |
| Average response time | 25.62s |

All experiments were conducted while preserving the baseline implementation.

## 3. Experiment 1 — Expanded Citation Instructions

### Hypothesis

Explicit instructions encouraging the language model to select only necessary supporting sources would reduce irrelevant citations.

### Method

The generation prompt was expanded to instruct the model to:

- Select sources directly supporting the answer.
- Use the smallest sufficient set of citations.
- Avoid citing passages merely related to the topic.
- Preserve evidence supporting different parts of compound answers.

No retrieval, chunking or model configuration changes were introduced.

### Results

The targeted conveyor inspection question continued returning four citations, of which only two directly established the inspection frequency.

| Metric | Baseline | Candidate |
|---|---:|---:|
| Returned citations | 4 | 4 |
| Relevant citations | 2 | 2 |
| Citation accuracy | 50% | 50% |

### Decision

The modification was reverted because it demonstrated no improvement on the targeted question.

The experiment was limited to an initial screening test and does not establish that expanded citation instructions are ineffective across all questions.

## 4. Experiment 2 — Answer-Aware Semantic Citation Filtering

### Hypothesis

Comparing the semantic similarity of returned citations against the combined question and answer could identify irrelevant supporting passages.

### Method

The existing nomic-embed-text model and stored ChromaDB embeddings were used to calculate cosine similarity.

The comparison was performed between:

- An embedding of the question and generated answer.
- The stored embedding of each selected supporting chunk.

The cosine similarity formula is:

```text
similarity(A, B) = dot(A, B) / (norm(A) * norm(B))
```

### Preliminary Threshold Testing

A subset containing 22 relevant and five irrelevant citations was examined.

| Threshold | Relevant citations retained | Irrelevant citations removed |
|---|---:|---:|
| 0.60 | 22/22 | 0/5 |
| 0.65 | 22/22 | 0/5 |
| 0.70 | 22/22 | 2/5 |
| 0.75 | 19/22 | 3/5 |
| 0.80 | 8/22 | 5/5 |

A threshold of 0.70 was selected for further evaluation.

### Full-Dataset Simulation

The filtering mechanism was simulated across all 30 baseline evaluation questions.

The following safeguards were introduced:

- Single-source answers were preserved.
- Filtering could not remove every citation.
- At least one citation from each originally cited document was preserved.
- Missing embeddings prevented filtering for the affected question.

| Metric | Baseline | Simulated filtering |
|---|---:|---:|
| Total citations | 49 | 46 |
| Relevant citations | 44 | 42 |
| Irrelevant citations | 5 | 4 |
| Citation accuracy | 89.80% | 91.30% |
| Relevant citation retention | 100% | 95.45% |

### Analysis

Although simulated citation accuracy exceeded the assignment target, the filter removed two relevant citations while eliminating only one irrelevant citation.

Semantic similarity measures relatedness rather than factual entailment. Consequently, relevant supporting passages may receive lower similarity scores than unrelated passages discussing the same topic.

The selected threshold was also derived from a subset of the evaluation dataset rather than an independent validation set.

### Decision

The filtering mechanism was not integrated into the application.

The modest improvement in citation precision did not justify the additional processing stage and potential loss of necessary supporting evidence.

## 5. Experiment 3 — Task-Specific Synthesis Instructions

### Hypothesis

Explicit instructions requiring the model to distinguish between entities, activities and conditions would improve compound answers.

### Method

Additional generation instructions encouraged the model to:

- Answer each requested part of a compound question.
- Use information applicable to the requested task.
- Avoid combining requirements from unrelated activities.
- Preserve restrictions, exceptions and prohibitions.

Six questions were tested, including four multi-document questions, one direct factual question and one unknown question.

Both prompt variants received identical retrieved evidence.

### Results

| Metric | Baseline | Candidate |
|---|---:|---:|
| Correct answers | 5/6 | 5/6 |
| Multi-document accuracy | 75% | 75% |
| Direct factual accuracy | 100% | 100% |
| Unknown refusal | Correct | Correct |

The candidate removed some unnecessary PPE information and improved citation selection. However, it continued to incorrectly associate nitrile gloves with machining.

### Decision

The candidate was not adopted because it did not improve answer correctness.

## 6. Experiment 4 — Sentence-Level Context Formatting

### Hypothesis

Separating individual procedure statements within the generation prompt would help the model distinguish between different activities.

### Method

Retrieved passages were reformatted using line breaks between numbered procedure statements and ordinary sentences.

The indexed documents, retrieved chunks, source identifiers, model settings and generation instructions remained unchanged.

### Results

| Metric | Baseline | Formatted context |
|---|---:|---:|
| Correct answers | 5/6 | 5/6 |
| Multi-document accuracy | 75% | 75% |

The formatting modification did not resolve the incorrect machining PPE answer.

It also introduced citation-selection regressions, including an unrelated equipment citation and omission of necessary supporting evidence.

### Decision

The modification was rejected because it introduced grounding errors without improving answer correctness.

## 7. Experiment 5 — Sentence-Level Evidence Identifiers

### Hypothesis

Assigning identifiers to individual supporting statements rather than complete chunks would improve evidence precision and task-specific interpretation.

### Method

The retrieved chunks were divided into individual statements using regular expressions.

Each statement received a unique evidence identifier.

Example:

```text
[S2.1] Machining requirements
[S2.2] Press operation requirements
[S2.3] Lubrication requirements
```

The model returned selected evidence identifiers alongside its answer.

Python validated the identifiers and mapped them to the original document, page, section and supporting statement.

Nine questions were selected for targeted testing.

### Results

| Metric | Result |
|---|---:|
| Answer correctness | 8/9 |
| Multi-document accuracy | 75% |
| Structurally valid responses | 9/9 |
| False refusals | 0 |
| Average generation time | 30.33s |

The conveyor inspection question improved from two relevant citations out of four to two relevant citations out of two.

However, the tool inspection interval question returned a correct numerical answer while citing only a synthetic-document disclaimer.

The machining PPE question remained incomplete because the model omitted a necessary prohibition.

### Decision

Sentence-level evidence selection was rejected because improved citation granularity did not consistently improve factual grounding.

The experiment also demonstrated that structural output validation cannot establish semantic correctness.

## 8. Experiment Summary

| Experiment | Principal outcome | Decision |
|---|---|---|
| Expanded citation instructions | No demonstrated improvement | Rejected |
| Semantic citation filtering | Higher simulated precision but loss of relevant evidence | Rejected |
| Task-specific synthesis instructions | Improved some citations, unchanged correctness | Not adopted |
| Sentence-level context formatting | Introduced citation regressions | Rejected |
| Sentence-level evidence identifiers | Mixed improvements and grounding failures | Rejected |

The original source-ID-based generation architecture was retained because none of the tested alternatives demonstrated a sufficiently reliable overall improvement.

## 9. Final Implementation Evaluation

Following API alignment, backend session persistence and migration to a mixed PDF/TXT corpus, the retained RAG architecture was evaluated again.

| Metric | Original baseline | Final implementation |
|---|---:|---:|
| Answer correctness | 96.67% | 93.33% |
| Retrieval hit rate@5 | 100% | 100% |
| Citation accuracy | 89.80% | 87.50% |
| Unknown refusals | 4/4 | 3/4 |
| Average response time | 25.62s | 22.90s |
| Indexed chunks | 140 | 137 |

This comparison reflects multiple application and corpus changes. It is not a controlled experiment isolating the effect of any single modification.

## 10. Chunk Configuration Comparison on the Supplied Corpus

The current mixed-format documents were extracted and chunked with the existing section- and page-aware algorithm using 200/250/30 and 500/550/80 words (target/nominal maximum/overlap). Both configurations produced the same 137 ordered chunks, including text, page and section metadata. The chunks averaged 43.11 words, with a median of 40 and maximum of 97 words. Short sections and page boundaries prevented either target from being reached.

No question-based evaluation or re-indexing was performed for this comparison. It does not establish that the configurations behave identically on longer documents. The development configuration was subsequently updated to a 500-word target and 80-word overlap; official scores remain from the earlier configuration.

## 11. Deferred Experiments

The following improvements remain candidates for future investigation:

- Section-aware versus fixed-size chunking.
- Compare chunking on longer sections and unseen documents, including larger effective chunks.
- Vector-only versus hybrid retrieval.
- Compound question decomposition.
- Additional answer verification.
- Improved ambiguity handling.
- Retrieval scalability optimisation.
- CPU inference latency optimisation.
- Evaluation on larger enterprise document collections.

No performance claims are made for these untested approaches.

## 12. Experimental Limitations

The experiments used a small synthetic document collection and targeted subsets of the existing evaluation dataset.

Several questions were reused during development, limiting the independence of the evaluation.

Some experiments compared candidates against previously recorded baseline answers rather than rerunning both variants under identical conditions.

Citation relevance was manually assessed. Semantic filtering results were simulated rather than measured through an integrated production pipeline.

The findings should therefore be interpreted as engineering evidence supporting implementation decisions, rather than statistically generalisable conclusions.

## 13. Conclusion

The experiments demonstrate that increasing prompt complexity, citation granularity or semantic filtering does not necessarily improve document-grounded question answering.

FactoryMind AI retains a comparatively simple source-ID-based architecture because it provided the strongest observed balance between answer correctness, grounding reliability and implementation complexity.

Future improvements should be evaluated using independent datasets and controlled comparisons before integration.
