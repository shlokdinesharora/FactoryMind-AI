# FactoryMind AI — Evaluation Report

## 1. Objective

The objective of this evaluation is to assess the accuracy, retrieval effectiveness, citation relevance, conversational capabilities and response latency of FactoryMind AI, a fully local Retrieval-Augmented Generation (RAG) application.

The evaluation also investigates alternative approaches to improving evidence selection and multi-document answer synthesis.

## 2. Experimental Setup

| Component | Configuration |
|---|---|
| Generation model | Phi4-mini |
| Embedding model | nomic-embed-text |
| Inference runtime | Ollama |
| Vector database | ChromaDB |
| Retrieval | Hybrid BM25 and vector search |
| Chunking | Section-aware and sentence-aware |
| Target chunk size | 200 words |
| Chunk overlap | 30 words |
| Retrieved chunks | 5 |
| Knowledge base | 17 PDF and 3 TXT documents |
| Indexed chunks | 137 |
| Inference hardware | CPU |
| Evaluation date | 17 December 2026 |

## 3. Evaluation Methodology

A fixed dataset of 30 questions was used to evaluate the application.

| Question category | Count |
|---|---:|
| Direct factual | 12 |
| Paraphrased | 6 |
| Multi-document | 4 |
| Conversational follow-up | 4 |
| Out-of-scope | 4 |
| **Total** | **30** |

The automated evaluation runner executes questions through the application's chat API using independent session identifiers. Conversational questions include a preceding setup request to establish context.

Generated answers and citations are manually reviewed against the expected answers and supporting documents.

The following metrics are calculated:

- **Answer correctness:** Fully correct answers divided by total questions.
- **Hit rate@5:** Answerable questions for which at least one expected document appears among the five retrieved chunks.
- **Citation accuracy:** Relevant supporting citations divided by total returned citations.
- **Unknown refusals:** Correct refusals of questions containing unavailable information.
- **Response latency:** Average end-to-end response time for scored questions, excluding conversational setup requests.

## 4. Final Results

| Metric | Target | Achieved | Status |
|---|---:|---:|---|
| Answer correctness | ≥75% | 93.33% | Passed |
| Document-level hit rate@5 | ≥80% | 100% | Passed |
| Citation accuracy | ≥90% | 87.50% | Below target |
| Unknown refusals | 4/4 | 3/4 | Below target |
| Average response time | <20s | 22.90s | Below target |

The system correctly answered 28 of 30 questions and returned 42 relevant citations out of 48. No API errors occurred.

### Category-wise Performance

| Category | Correct | Accuracy |
|---|---:|---:|
| Direct factual | 12/12 | 100% |
| Paraphrased | 6/6 | 100% |
| Multi-document | 3/4 | 75% |
| Conversational follow-up | 4/4 | 100% |
| Out-of-scope | 3/4 | 75% |

All expected documents were retrieved for the four multi-document questions. Additionally, 29 of 30 responses completed within 35 seconds.

## 5. Baseline Comparison

The original Phi-SourceID-V3 implementation was evaluated using a corpus of 20 PDF documents. The final implementation uses a mixed-format corpus and backend-managed conversational sessions.

| Metric | Original V3 | Final implementation |
|---|---:|---:|
| Answer correctness | 96.67% | 93.33% |
| Retrieval hit rate@5 | 100% | 100% |
| Citation accuracy | 89.80% | 87.50% |
| Unknown refusals | 4/4 | 3/4 |
| Average response time | 25.62s | 22.90s |
| Indexed chunks | 140 | 137 |

Average response time decreased by approximately 10.6%, while answer correctness and citation accuracy declined slightly.

Because document format, session management and runtime conditions differed between evaluations, these changes cannot be attributed to a single factor.

## 6. Comparative Experiment

An answer-aware semantic citation filtering experiment was conducted using stored chunk embeddings and the combined question-answer representation.

A cosine similarity threshold of 0.70 was selected through preliminary testing. Safeguards preserved single-source answers and at least one citation from each originally cited document.

| Metric | Original citations | Simulated filtering |
|---|---:|---:|
| Total citations | 49 | 46 |
| Relevant citations | 44 | 42 |
| Irrelevant citations | 5 | 4 |
| Citation accuracy | 89.80% | 91.30% |

Although filtering exceeded the citation accuracy target in simulation, it removed two relevant citations while eliminating only one irrelevant citation.

The approach was therefore rejected because semantic similarity does not reliably establish factual support.

Additional experiments involving prompt modifications, sentence-level context formatting and sentence-level evidence identifiers did not produce consistent improvements in answer correctness and grounding.

## 7. Failure Analysis

Three principal weaknesses were identified:

- **Task-specific interpretation:** The model incorrectly combined machining and lubrication PPE requirements despite retrieving the appropriate safety document.
- **Citation selection:** Some correct answers were accompanied by passages that did not directly establish the requested information.
- **Unknown-question handling:** The model inferred an answer about the manufacturer of fictional equipment rather than returning the expected insufficient-information refusal.

These failures demonstrate that successful retrieval and valid source identifiers do not guarantee correct interpretation or semantic grounding.

## 8. Limitations

The evaluation uses a small synthetic corpus and a fixed set of questions, some of which were also used during development. Consequently, the measured performance should not be interpreted as independent validation on unseen enterprise documents.

Retrieval accuracy is measured at the document level rather than the exact supporting-passage level. Citation relevance is manually assessed.

CPU-based inference remains a latency constraint. Larger document collections, extended conversations and more complex enterprise policies require further testing.

## 9. Conclusion

FactoryMind AI achieved 93.33% answer correctness and 100% document-level retrieval hit rate, exceeding the corresponding assignment targets.

The application successfully demonstrates local document ingestion, hybrid retrieval, grounded answer generation, source citations and persistent conversational sessions.

Citation relevance, unknown-question refusal reliability and response latency remain areas for improvement. The evaluated architecture was retained because the tested alternatives did not consistently improve overall reliability.

FactoryMind AI is an educational prototype and is not validated for real industrial safety or operational decision-making.