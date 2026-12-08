"""On-chain smoke rounds for CommitRevealForecastResolver (Studio Next).

Runs two full rounds end to end:
  Round 1 BTC-20261208-001: BTC/USD bucket from Coinbase spot API;
    two participants commit + reveal, resolve, read back.
  Round 2 HN-20261208-001: Hacker News top story id parity;
    participant B commits but never reveals (reputation decay proof).

Usage: python3 smoke.py <contractAddress> <round: 1|2>
Writes progress to stdout and a JSON summary to /tmp/ic3_smoke_r<N>.json.
Test GEN only.
"""
import hashlib
import json
import subprocess
import sys
import time

from eth_account import Account
from web3 import Web3

RPC = "https://studio-next.genlayer.com/api"
CHAIN_ID = 61997
CONTRACT = sys.argv[1]
ROUND = int(sys.argv[2])
SCRIPTS = "/home/hatch/workspace/genlayer/ic3-commit-reveal/scripts"

w3 = Web3(Web3.HTTPProvider(RPC))


def load_account(path):
    data = json.load(open(path))
    return Account.from_key(data.get("key") or data["privateKey"])


AGENT = load_account("/home/hatch/workspace/genlayer/agent-wallet.json")
PART_B = load_account(SCRIPTS + "/.participant-b-key.json")


def build_call(sender, fn, args):
    out = subprocess.run(
        ["node", "build_call.mjs", sender, CONTRACT, fn, json.dumps(args)],
        cwd=SCRIPTS, capture_output=True, text=True, timeout=120,
    )
    if "---TX---" not in out.stdout:
        raise RuntimeError("build_call failed: " + out.stdout[-500:] + out.stderr[-500:])
    block = out.stdout.split("---TX---")[1].strip().splitlines()[0]
    return json.loads(block)


def send(acct, fn, args):
    txj = build_call(acct.address, fn, args)
    nonce = w3.eth.get_transaction_count(acct.address, "latest")
    txobj = {"to": txj["to"], "from": acct.address,
             "data": txj["data"], "value": int(txj["value"])}
    est = w3.manager.request_blocking("eth_estimateGas", [txobj])
    est = int(est, 16) if isinstance(est, str) else int(est)
    tx = {"to": txj["to"], "data": txj["data"], "value": int(txj["value"]),
          "gas": int(est * 1.2), "gasPrice": 0, "nonce": nonce,
          "chainId": CHAIN_ID}
    signed = acct.sign_transaction(tx)
    txhash = w3.eth.send_raw_transaction(signed.raw_transaction).hex()
    print(f"  {fn} by {acct.address[:10]}... tx {txhash}", flush=True)
    return txhash


def poll(txhash, sender, timeout=900):
    target = txhash.lower().replace("0x", "")
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        try:
            txs = w3.manager.request_blocking(
                "sim_getTransactionsForAddress", [sender])
        except Exception as exc:
            print("  poll error:", str(exc)[:120], flush=True)
            time.sleep(10)
            continue
        for tx in txs or []:
            if str(tx.get("hash", "")).lower().replace("0x", "") == target:
                status = str(tx.get("status") or "")
                if status != last:
                    print("  status:", status, flush=True)
                    last = status
                if status.upper() in ("FINALIZED", "ACCEPTED"):
                    return tx
                if status.upper() in ("UNDETERMINED", "CANCELED", "FAILED"):
                    raise RuntimeError("tx ended " + status)
                break
        time.sleep(10)
    raise RuntimeError("poll timeout for " + txhash)


def call(acct, fn, args):
    txhash = send(acct, fn, args)
    tx = poll(txhash, acct.address)
    result_name = tx.get("txExecutionResultName")
    print("  execution:", result_name, flush=True)
    return txhash, tx


def commitment(round_id, sender, probs, salt):
    msg = ("CRFR1\n" + round_id + "\n" + sender.lower() + "\n"
           + ",".join(str(p) for p in probs) + "\n" + salt)
    return hashlib.sha256(msg.encode("utf-8")).hexdigest()


def wait_until(ts, label):
    while time.time() < ts:
        remaining = int(ts - time.time())
        print(f"  waiting {label}: {remaining}s", flush=True)
        time.sleep(min(30, max(1, remaining)))


def run_round(round_id, question, buckets, source, forecasts, revealers):
    summary = {"round_id": round_id, "txs": {}}
    now = int(time.time())
    commit_deadline = now + 480
    reveal_deadline = now + 960
    print(f"create_round {round_id} commit_by={commit_deadline} "
          f"reveal_by={reveal_deadline}", flush=True)
    summary["txs"]["create"], _ = call(AGENT, "create_round", [
        round_id, question, json.dumps(buckets), source,
        commit_deadline, reveal_deadline,
    ])
    for acct, probs, salt in forecasts:
        digest = commitment(round_id, acct.address, probs, salt)
        summary["txs"]["commit_" + acct.address[:8]], _ = call(
            acct, "commit", [round_id, digest])
    wait_until(commit_deadline + 5, "commit deadline")
    for acct, probs, salt in forecasts:
        if acct.address in revealers:
            summary["txs"]["reveal_" + acct.address[:8]], _ = call(
                acct, "reveal", [round_id, json.dumps(probs), salt])
    wait_until(reveal_deadline + 5, "reveal deadline")
    summary["txs"]["resolve"], _ = call(AGENT, "resolve", [round_id])
    return summary


def read_back(round_id):
    out = subprocess.run(
        ["node", "verify.mjs", CONTRACT, "round", round_id],
        cwd=SCRIPTS, capture_output=True, text=True, timeout=120,
    )
    print(out.stdout, flush=True)
    return out.stdout


def main():
    if ROUND == 1:
        summary = run_round(
            "BTC-20261208-001",
            "What will the BTC/USD spot price be at resolution time?",
            ["below 40000 USD", "40000 to 60000 USD", "above 60000 USD"],
            "https://api.coinbase.com/v2/prices/BTC-USD/spot",
            [(AGENT, [500, 9000, 500], "agent-salt-r1-2026"),
             (PART_B, [2000, 6000, 2000], "partb-salt-r1-2026")],
            {AGENT.address, PART_B.address},
        )
    else:
        summary = run_round(
            "HN-20261208-001",
            "Will the top Hacker News story id be even or odd at "
            "resolution time?",
            ["even", "odd"],
            "https://hacker-news.firebaseio.com/v0/topstories.json",
            [(AGENT, [7000, 3000], "agent-salt-r2-2026"),
             (PART_B, [4000, 6000], "partb-salt-r2-2026")],
            {AGENT.address},  # B never reveals: decay demonstration
        )
    summary["readback"] = read_back(summary["round_id"])
    for acct in (AGENT, PART_B):
        out = subprocess.run(
            ["node", "verify.mjs", CONTRACT, "reputation", acct.address],
            cwd=SCRIPTS, capture_output=True, text=True, timeout=120,
        )
        print(out.stdout, flush=True)
        summary["reputation_" + acct.address[:8]] = out.stdout
    path = f"/tmp/ic3_smoke_r{ROUND}.json"
    json.dump(summary, open(path, "w"), indent=2)
    print("summary written to", path, flush=True)


if __name__ == "__main__":
    main()
