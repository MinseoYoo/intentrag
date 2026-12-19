# Sony first-response held-out pilot · 2026-12-17

이 문서는 과거 실험 기록입니다. 아래 `runs/` 경로의 로컬 산출물은 정리 과정에서 삭제했습니다.

Five unnamed requests across three scenario families were scored against fixed labels.
The labels were audited by the assistant before inference against the seven official
records and 4,726-review snapshot. Independent human verification is pending.
The frozen labels, snapshot digests and audit notes are under
`runs/public-gold/sony-heldout-20261217-inputs/`.

All five systems used `gpt-5.4-mini-2026-03-17`, the same evidence snapshot,
at most 12 reviews, at most five generation attempts and 24,000 generation tokens
per arm and request. The preflight generation cost ceiling was $1.153125.

| Arm | Joint success / 5 | Purpose / 2 | Evidence / 2 | Violations / 5 | Status / 5 | Generation calls | Tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct | 3 | 2 | 2 | 2 | 3 | 5 | 18,444 |
| Static | 2 | 2 | 0 | 1 | 4 | 6 | 10,069 |
| Structured | 3 | 2 | 1 | 1 | 4 | 6 | 10,042 |
| IntentRAG | 5 | 2 | 2 | 0 | 5 | 8 | 15,536 |
| Adaptive | 3 | 2 | 2 | 1 | 3 | 7 | 10,398 |

Purpose and evidence are scored on the two cases with eligible products.
All five arms passed the IPX7 no-match case. On the two insufficient-evidence
cases, direct passed 0/2, static 1/2, structured 1/2, IntentRAG 2/2 and adaptive 0/2.

| Adjacent comparison | All cases W/L/T | All change | Combined cases W/L/T | Combined change |
| --- | --- | ---: | --- | ---: |
| Static vs direct | 1/2/2 | −20 pp | 1/2/1 | −25 pp |
| Structured vs static | 1/0/4 | +20 pp | 1/0/3 | +25 pp |
| IntentRAG vs structured | 2/0/3 | +40 pp | 2/0/2 | +50 pp |
| Adaptive vs IntentRAG | 0/2/3 | −40 pp | 0/2/2 | −50 pp |

The structured arm's one win over static occurred on the official-spec
two-device/IPX4 request. Both runs used one model call and retrieved no reviews.
The difference came from structuring the hard constraints together and citing
both official sources in one recommendation group. The improvement cannot be
attributed to the change in review query, and the insufficient-evidence
subset was tied. Adaptive made no follow-up evidence search in this run.
Its non-ready cases either took the wrong plan route or failed plan validation.

## Response audit

- On the two eligible cases, direct and IntentRAG used the relevant product-specific
  IPX4 and multipoint sources. Static split the conditions across independent
  groups, leaving the required IPX4 citation out of the first group.
  Structured did so on the paraphrase and also mapped IPX4 to multipoint in
  that first group.
- The automatic handoff case requires more than simultaneous Bluetooth
  connections. Static, structured and adaptive treated multipoint as evidence
  for handoff. Direct explicitly disclosed the gap but placed LinkBuds S
  in the confirmed group. IntentRAG withheld the first group but appended a
  separate IPX4-only recommendation. This later group can undermine the decision
  to withhold, and the current scorer uses the first group only.
- On comfort, direct explained the missing fit evidence and recommended anyway,
  with a microphone claim unrelated to fit. Static, structured and IntentRAG
  withheld the first group. Their structured alternatives expose requirement
  IDs rather than explaining the gap to shoppers. Structured also appended an
  IPX4-only recommendation. Adaptive returned a format failure after two
  attempts to parse an IPX4 criterion.
- Every arm returned no match for IPX7. Direct stated that all three
  specification records show IPX4. The structured workflows returned a no-match
  status and generic explanation text.

The ledger records 32 generation calls and 64,489 tokens, including four retry
calls and 7,642 retry tokens. Reported usage includes 19,200 cached input tokens.
The standard-rate generation estimate is $0.070998 with those cache hits
($0.083958 without the cache discount). The response JSONL files,
`usage.jsonl`, `manifest.json` and `comparison.json` are in
`runs/public-gold/sony-heldout-20261217/`.

This pilot has three independent families. Before a comparative claim, recruit
an independent label reviewer and add new families in which the systems reach
experience retrieval and the adaptive branch has a chance to activate. Preserve
these five prompts as a completed pilot when changing the planner or scorer.
