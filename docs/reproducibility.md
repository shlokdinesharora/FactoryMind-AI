# Evaluation Reproducibility

## Objective

The final FactoryMind AI implementation was evaluated twice to assess the repeatability of retrieval, answer generation, citation selection, refusal behaviour and response latency.

## Configuration

Both evaluations used the same application implementation, generation model, embedding model, retrieval configuration and 20-document mixed-format knowledge base containing 137 indexed chunks.

Both recorded evaluations used the original 200-word target, 250-word maximum and 30-word overlap. The later development configuration uses 500/550/80; see `docs/experiments.md` for the chunk comparison.

The same 30 evaluation questions and manual scoring criteria were used.

Evaluation hardware:

- Intel Core i5-9300HF, 4 cores and 8 threads.
- 8 GB RAM.
- NVIDIA GeForce GTX 1050.
- Windows 11, 64-bit.
- Python 3.11.9.
- Ollama 0.40.19.
- CPU-only generation inference.

## Results

| Metric | Run 1 | Run 2 |
|---|---:|---:|
| Answer correctness | 93.33% | 93.33% |
| Document-level hit rate@5 | 100% | 100% |
| Citation accuracy | 87.50% | 87.50% |
| Unknown refusals | 3/4 | 3/4 |
| Multi-document accuracy | 75% | 75% |
| Conversational accuracy | 100% | 100% |
| Multi-document retrieval coverage | 100% | 100% |
| Average response time | 22.90s | 25.44s |
| Responses below 35 seconds | 29/30 | 29/30 |
| API errors | 0 | 0 |

## Observations

Both evaluations produced identical answer text, retrieved document rankings and citation selections for the fixed evaluation dataset.

The same two questions were classified as incorrect, and the same six citations failed the supporting-passage relevance criterion.

The average response time increased by approximately 11.1% during the second evaluation. This indicates that runtime performance remains sensitive to execution conditions, even when answer quality is unchanged.

## Conclusion

The repeated evaluation demonstrates strong repeatability of retrieval and generation behaviour under the tested configuration.

The original evaluation remains the official submission result. The second evaluation is retained as supporting reproducibility evidence rather than replacing the original result.

Two evaluation runs on a fixed synthetic dataset do not establish universal determinism, statistical reliability or generalisation to unseen enterprise documents.
