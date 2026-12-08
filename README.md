# Commit-Reveal Forecast Resolver

An Intelligent Contract for GenLayer that runs forecasting rounds
nobody can game by copying or revising: forecasts are committed as
hashes before the outcome is knowable, revealed against the hash,
resolved from one pre-registered official source, and scored with a
proper scoring rule (Brier) by deterministic code.

## Why this mechanism

Decentralised forecasting breaks in two familiar ways: participants
copy the current leader's forecast, and participants quietly revise
their forecast after seeing partial outcomes. Both are impossible
here:

- **Copying is impossible.** During the commit window only
  `sha256(round_id, sender, distribution, salt)` is on-chain. The
  hash binds the sender address, so even copying someone else's
  commitment verbatim cannot be revealed by the copier (covered by
  an adversarial test).
- **Revision is impossible.** The reveal recomputes the hash; any
  changed distribution or salt is rejected.
- **Silent exit is costly.** Committing and never revealing is
  recorded on-chain and decays the participant's reputation.
- **Resolution cannot be relitigated.** The outcome buckets and the
  single official source URL are fixed in `create_round`, before any
  forecast exists. Validators fetch that source and use an LLM only
  to map its content onto one pre-registered bucket — a small
  discrete value where exact agreement is a sound equivalence
  principle. If the source does not determine an outcome, the round
  is voided and nobody is scored or penalised.
- **Scoring is not an LLM opinion.** Brier scores, points, ranking
  and reputation updates are pure integer arithmetic, recomputed by
  every validator from the stored reveals. A leader whose scores are
  not exactly reproducible is rejected.

## How a round works

| Step | Call | Rules enforced |
| --- | --- | --- |
| Open | `create_round(round_id, question, buckets_json, source_url, commit_deadline, reveal_deadline)` | 2–8 unique bucket labels; one http(s) source; deadlines ordered, windows ≥ 60 s |
| Commit | `commit(round_id, commitment)` | Before commit deadline; one commitment per sender; 64-hex SHA-256 |
| Reveal | `reveal(round_id, probs_json, salt)` | In reveal window; basis points sum to 10,000; hash must match the sender-bound commitment |
| Resolve | `resolve(round_id)` | After reveal deadline; anyone may call; validators independently fetch the source and must agree on the bucket |
| Read | `get_round(round_id)`, `get_reputation(address)` | Forecasts stay hidden (`probs: null`) until revealed |

Forecasts are probability distributions in basis points
(e.g. `[500, 9000, 500]`). The commitment is
`sha256("CRFR1\n<round_id>\n<sender>\n<bp,csv>\n<salt>")`.

## Scoring and reputation

- **Brier score** (micro-units, ×1,000,000): `Σ (p_k − y_k)²`,
  computed in integers as `(Σ (bp_k − 10000·y_k)² + 50) // 100`.
  0 is perfect; 2,000,000 is the worst possible.
- **Points:** `1,000,000 − brier_micro / 2`.
- **Ranking:** Brier ascending, then reveal order, then address —
  a total order with no ties left ambiguous.
- **Reputation:** starts at 500,000. Each scored round moves it a
  quarter of the way toward the round's points (EMA). Each
  non-revelation applies the same decay minus a 100,000 penalty,
  floored at 0. Reputation, round counts and lifetime Brier totals
  are readable via `get_reputation`.

All arithmetic is integer-only: GenLayer calldata has no float type,
and integer math makes leader/validator recomputation bit-exact.

## Tests

55 stdlib-only unit tests (`python3 -m unittest
tests.test_forecast_resolver`), covering:

- round creation validation (buckets, source, deadlines, windows);
- commit rules (double commit, late commit, bad hex, hidden
  forecasts);
- reveal rules (early/late reveal, hash mismatch, non-committer,
  double reveal, basis-point validation, salt bounds);
- adversarial cases: copied commitment cannot be revealed by the
  copier; cross-round replay rejected;
- scoring boundaries (perfect = 0, worst = 2,000,000, uniform,
  rounding) and tie-breaking by reveal order;
- resolution: validator disagreement blocks and can be retried,
  tampered leader scores rejected, invalid LLM bucket rejected,
  source-fetch failure leaves the round open, zero-reveal rounds,
  voided rounds (no scores, no penalties);
- reputation EMA accumulation over 3 rounds and the 0 floor after
  repeated non-revelation.

## On-chain proof (Studio Next testnet, chain 61997)

See `ONCHAIN_PROOF.md` for the deployment and two full live rounds
(BTC/USD bucket from the Coinbase spot API; Hacker News top-story
parity, including a deliberate non-revelation and its reputation
decay).

## Layout

```
contracts/forecast_contract.py   the Intelligent Contract
tests/genlayer_stub.py           stdlib stub of the genlayer SDK
tests/test_forecast_resolver.py  55 unit tests
scripts/build_deploy.mjs         build deploy tx (genlayer-js)
scripts/build_call.mjs           build method-call tx
scripts/sign_broadcast.py        sign + broadcast (testnet key)
scripts/tx_poll.py               poll tx finalisation
scripts/verify.mjs               read get_round / get_reputation
scripts/code_check.py            on-chain code vs local source
scripts/smoke.py                 the two on-chain smoke rounds
```
