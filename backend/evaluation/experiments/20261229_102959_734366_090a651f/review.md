# General pipeline evaluation, 29 December 2026

This separate run used the repository's general RAG pipeline on the fixed 30-question set. The prior PPE-specific and follow-up heuristic changes were removed before collection. Each follow-up received its setup question in a fresh session. Answers and all 48 citations were reviewed before scoring.

| Metric | This run | Recorded official run |
| --- | ---: | ---: |
| Correct answers | 28/30 (93.33%) | 28/30 (93.33%) |
| Correct citations | 42/48 (87.5%) | 42/48 (87.5%) |
| Retrieval hit at five | 100% | 100% |
| Unknown refusals | 3/4 | 3/4 |
| Average answer time | 28.08 s | 22.90 s |
| Answers under 35 s | 23/30 | 29/30 |
| API errors | 0 | 0 |

The two wrong answers repeated known issues. M01 recommended nitrile gloves for CL-200 machining despite the cited PPE procedure saying not to wear gloves near the spindle. U03 inferred that the CV-3 had no manufacturer from a synthetic training disclaimer, which does not establish that claim.

Two answers were factually correct but cited weak evidence. D07 answered ISO VG 46 for the HP-50 guide columns but cited the hydraulic tank oil and an unrelated power-failure overview. P04 answered the 100-minute tool inspection interval but included two unrelated procedural citations. These were counted as incorrect citations. M01's citation count follows the existing rubric: passages supporting some stated facts count even when the answer as a whole is wrong.

The 30-question score gives no measured gain over the recorded run. The mean latency was higher in this run, but local CPU conditions were not controlled between runs. The task-specific changes were rolled back, and the code working tree is clean. The remaining failures are real but the small fixed set does not justify integrating another unproven retrieval or model change.

- [Reviewed results](evaluation_results.csv)
- [Scored summary](evaluation_summary.json)
