# Grounding screens, 24 Dec 2026

Baseline commit and restore branch: `01a5a40` / `backup/pre-grounding-20261224`. All runs replayed saved top-five retrieval traces with the production Phi4-mini prompt and CPU generation settings. The 26-question broad replay omitted F01-F04 because those require conversation history, which the isolated replay does not supply. No production RAG, index, official evaluation result, or dashboard file was changed.

## Numbered procedure statement selection

The first candidate selected the highest-overlap numbered step in each retrieved procedure chunk. The initial lexical rule corrected M01, but selected the HP-50 press-operation PPE for M02 instead of lubrication PPE. Keeping hyphenated equipment IDs whole and normalizing `lubricate`/`lubrication` corrected M02. The resulting 12-question screen (`context_selection_20261224_120048_181151`) answered M01-M04 correctly and refused U03, but R11 still made an unsupported manufacturer claim. M03 cited all five passages, including a belt-isolation step irrelevant to the answer. A paired unchanged-context run (`context_selection_20261224_120410_632345`) repeated M01's incorrect glove requirement, correctly refused U03, and cited only the two directly supporting M03 passages. Thus M01 is a credible improvement; U03's changed answer cannot be credited to this selection.

Requiring two overlapping query terms before selecting a step (`context_selection_20261224_120627_672412`) retained the correct M01/M02 answers and restored M03's two citations. M04 then cited all five passages, and R11 remained wrong. This candidate was rejected because source precision regressed and the unknown-manufacturer issue remained.

## Omitting header-only chunks

The separate candidate removed retrieved chunks consisting only of synthetic-document page headers. R11 correctly refused in three screens (`context_selection_20261224_120940_400453`, `context_selection_20261224_121136_733555`, `context_selection_20261224_122113_882326`); the paired unchanged context (`context_selection_20261224_122010_300213`) repeated the unsupported manufacturer claim. U03 refused with the filter, but unchanged context gave both a refusal and an unsupported answer in separate screens, so this question is unstable across runs.

The 26-question broad replay (`context_selection_20261224_121156_938317`) had 25 factually correct answers/refusals; M01 stayed wrong. This is one more correct answer than the official 26-question subset, where M01 and U03 were wrong. Citation counts sometimes increased; full manual citation review was not repeated. In an added metadata check using the same PW-10 retrieval set, the baseline answered the document date `09 Dec 2026` (`context_selection_20261224_122239_301124`), while the header filter refused (`context_selection_20261224_122302_413828`). Reject the unconditional filter because it removes useful document metadata.

## Response time

The timed four-question paired replay used the same warm local CPU model and saved evidence (`context_selection_20261224_122010_300213` baseline; `context_selection_20261224_122113_882326` filtered). Wall time in seconds:

| Question | Baseline | Filtered |
| --- | ---: | ---: |
| R11 | 23.521 | 11.048 |
| U03 | 11.240 | 7.349 |
| M02 | 14.222 | 16.037 |
| M03 | 9.467 | 10.102 |

Mean: 14.613 to 11.134 seconds (3.479 seconds / 23.8% lower). Most of the difference came from removing header evidence in the two manufacturer questions. Four calls are insufficient to claim a general speed improvement; CPU load and generated token counts vary. The broad 26-question replay was not instrumented per question.

Neither candidate was integrated. The official 30-question result remains 28/30. The backup branch still points to the same production commit.
