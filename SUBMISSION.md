# Portal submission text — Commit-Reveal Forecast Resolver (Intelligent Contract)

Copy the sections below into the GenLayer Builder portal
(Intelligent Contracts contribution). Replace `<REPO-URL>` with the public
GitHub URL of this repo once pushed.

## Title

Commit-Reveal Forecast Resolver — copy-proof forecasting rounds with sender-bound commitments, source-bound resolution and Brier scoring

## Description

A reusable Intelligent Contract that runs forecasting rounds nobody can game by copying or revising. A creator fixes the question, 2–8 outcome buckets, one official resolution source URL and commit/reveal deadlines on-chain before any forecast exists. Participants commit sha256(round, sender, basis-point probability distribution, salt); the forecast never appears during the commit window, and because the hash binds the sender address, a copied commitment cannot be revealed by the copier. Reveals recompute the hash and reject any mismatch; committing and staying silent is recorded and decays reputation. After the reveal deadline anyone may resolve: validators fetch the official source and use an LLM only to map its content onto one pre-registered bucket (exact agreement on the bucket index), voiding the round if the source determines no outcome. Scoring is deterministic integer arithmetic — Brier score in micro-units, points, total-order ranking, and an EMA reputation with a non-revelation penalty — recomputed by every validator from the stored reveals, so a leader's scores must be exactly reproducible to be accepted. Distinct from evidence-screening and pairwise-ranking contracts: the mechanism is cryptographic commitment plus proper scoring. Live on Studio Next with two finalized rounds; 55 tests pass.

## What it judges

Which committed probability distribution forecast the resolved outcome best, under a proper scoring rule: every commitment, reveal, Brier score, rank and reputation change is stored on-chain and readable via `get_round(round_id)` and `get_reputation(address)`. Forecasts stay hidden until revealed.

## Evidence links

- Repository: <REPO-URL>
- Contract source: <REPO-URL>/blob/main/contracts/forecast_contract.py
- Live contract (Studio Next, chain 61997): 0xF90AC21F907b384553873F3029669095e04AbDEE
- Explorer (contract): https://explorer-studio-dev.genlayer.com/address/0xF90AC21F907b384553873F3029669095e04AbDEE
- Deploy TX: https://explorer-studio-dev.genlayer.com/tx/0x55bc349cfcd898871740e16c7f31eb6d2a09a38e5a2ace0d7bcd917025b117f1
- Round 1 resolve TX (BTC-20261208-001, BTC/USD bucket from Coinbase spot → resolved, evidence "47488.685"): https://explorer-studio-dev.genlayer.com/tx/0x6927df2476d07d98a0cc0623354bfae1b8cb7eee4a4e3234503f8faefd6798bb
- Round 2 resolve TX (HN-20261208-001, Hacker News top-story parity, incl. a deliberate non-revelation and its reputation decay): https://explorer-studio-dev.genlayer.com/tx/0x35f8004c09f5576c00bef46caef3d1aede0f2b0e78cea6c0b96933778f09492f
- On-chain proof doc: <REPO-URL>/blob/main/ONCHAIN_PROOF.md
- Tests: 55/55 passing locally (stdlib unittest, stubbed genlayer module) — `python3 -m unittest tests.test_forecast_resolver`
