# On-chain proof — Commit-Reveal Forecast Resolver

Network: GenLayer Studio Next testnet, chain 61997.
RPC: https://studio-next.genlayer.com/api
Deployer: agent wallet `0x490E757cb683489c77342CB07e587F39EFd5a661`
(test GEN from the Studio faucet only; no mainnet, no real money).
Second smoke participant: `0x15d834BF3286e6c4BB4ecF96090B63532B20784B`
(fresh testnet keypair funded with 0.3 test GEN from the agent wallet).

## Contract

- **Address:** `0xF90AC21F907b384553873F3029669095e04AbDEE`
- **Explorer:** https://explorer-studio-dev.genlayer.com/address/0xF90AC21F907b384553873F3029669095e04AbDEE
- **Deploy TX:** `0x55bc349cfcd898871740e16c7f31eb6d2a09a38e5a2ace0d7bcd917025b117f1`
  (FINALIZED, 3 agree / 2 idle)
- **Explorer (deploy tx):** https://explorer-studio-dev.genlayer.com/tx/0x55bc349cfcd898871740e16c7f31eb6d2a09a38e5a2ace0d7bcd917025b117f1
- On-chain code verified **byte-identical** to
  `contracts/forecast_contract.py` (26,834 bytes, sha256
  `eb42b90ca98ecf0f85ebb1b1b1186b9dfd0b9815efbba87b84b88fd6526b93d1`)
  via `gen_getContractCode` (`scripts/code_check.py`).

## Round 1 — BTC-20261208-001 (BTC/USD price bucket)

- Question: "What will the BTC/USD spot price be at resolution time?"
- Buckets: `below 40000 USD` / `40000 to 60000 USD` / `above 60000 USD`
- Official source (fixed at creation):
  `https://api.coinbase.com/v2/prices/BTC-USD/spot`
- TXs: create `0x2da8d9e9225dfa93d699e6968f1b6efceac5d8ca9e7ce44d982167f21ae2fc12`;
  commits `0x23d4567c7f8a4d494599343b8cc522574c0f6fac5d154a5d78ba07b47cfcdfad` (agent),
  `0x068cefeae78f6667061c605799aa6d660be7ee9c469c7e63f2aea307b91f12ab` (participant B);
  reveals `0x39fe7153e11fc0618d928fe41696ee2a6b9b85909f14bdd4f6285e3f9928d350` (agent),
  `0x2a89f0b73d50ac41ce062037565887c2434697050985b5b66ebce52afddc0a62` (participant B);
  resolve `0x6927df2476d07d98a0cc0623354bfae1b8cb7eee4a4e3234503f8faefd6798bb`
- **Read back via `get_round("BTC-20261208-001")`: status `resolved`,
  outcome_bucket 1, evidence `"47488.685"`** (the Coinbase spot price
  the validators fetched at resolution).
- Scores (Brier micro / points / rank):
  - Agent `[500, 9000, 500]`: 15,000 / 992,500 / 1
  - Participant B `[2000, 6000, 2000]`: 240,000 / 880,000 / 2
- Reputations after round 1: agent 623,125; participant B 595,000
  (EMA from the 500,000 start, exactly as specified).

## Round 2 — HN-20261208-001 (Hacker News top-story parity)

- Question: "Will the top Hacker News story id be even or odd at
  resolution time?"
- Buckets: `even` / `odd`
- Official source (fixed at creation):
  `https://hacker-news.firebaseio.com/v0/topstories.json`
- TXs: create `0x665de8729db3fc2470af404d977380a92c5733b64d97dd48c1a8554c32533d9c`;
  commits `0x75cdc2ebf70d5e1515a48256b11ac5a8f9beefa8184e967cd71c6fe233d30468` (agent),
  `0xc6f099436718888a76c9eca081966e08202ecaffe204d346f010f37aa6df94d6` (participant B);
  reveal `0x4ff5be296f3227853a75663c8062f1f363ef179b24050102ea50756350f95bd0` (agent only —
  participant B deliberately never revealed);
  resolve `0x35f8004c09f5576c00bef46caef3d1aede0f2b0e78cea6c0b96933778f09492f`
- **Read back via `get_round("HN-20261208-001")`: status `resolved`,
  outcome_bucket 0 (even), evidence `"50807594"`** (the top story id
  the validators fetched at resolution).
- Scores: agent `[7000, 3000]` → Brier 180,000 micro, 910,000 points,
  rank 1. Participant B is in `no_reveals`, excluded from the ranking.
- Reputations after round 2: agent 694,843 (EMA over two scored
  rounds); participant B 346,250 — decayed from 595,000 by the
  non-revelation penalty (`(3·595000)/4 − 100000`), with
  `no_reveal_count: 1` recorded on-chain.

## Reproduce the read-backs

```bash
cd scripts
node verify.mjs 0xF90AC21F907b384553873F3029669095e04AbDEE round BTC-20261208-001
node verify.mjs 0xF90AC21F907b384553873F3029669095e04AbDEE round HN-20261208-001
node verify.mjs 0xF90AC21F907b384553873F3029669095e04AbDEE reputation 0x490E757cb683489c77342CB07e587F39EFd5a661
python3 code_check.py 0xF90AC21F907b384553873F3029669095e04AbDEE ../contracts/forecast_contract.py
```
