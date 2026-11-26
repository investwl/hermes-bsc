#!/usr/bin/env python3.12
"""Find held token IDs for non-enumerable NFTs via Transfer event logs
(mints to wallet), and check per-token seal/reveal (sidecoo) and hatch (Agent Eggs).

Read-only. Prints found IDs + relevant per-token state.
"""
import json
import httpx
from Crypto.Hash import keccak

RPC = "https://bsc-rpc.publicnode.com"
WALLET = "0x1b8cdB9e482f64D016A9DD8cCE82B8258681bB8b"
TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"

def sel(sig):
    k = keccak.new(digest_bits=256); k.update(sig.encode()); return "0x" + k.hexdigest()[:8]

def rpc(method, params):
    try:
        r = httpx.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=25)
        j = r.json()
        if "error" in j:
            return None
        return j.get("result")
    except Exception:
        return None

def held_token_ids(ca):
    """Scan Transfer events to this wallet across a block window; collect tokenIds."""
    ids = set()
    latest = int(rpc("eth_blockNumber", []), 16) if rpc("eth_blockNumber", []) else 0
    b = max(131400000, latest - 2000000)
    try:
        logs = rpc("eth_getLogs", [{"address": ca, "topics": [TRANSFER_TOPIC,
                     "0x000000000000000000000000" + WALLET[2:].lower()],
                     "fromBlock": hex(b), "toBlock": "latest"}])
    except Exception:
        logs = None
    if logs:
        for L in logs:
            tid = int(L["topics"][3], 16)
            ids.add(tid)
    return sorted(ids)

def call(to, data):
    st, res = rpc("eth_call", [{"from": WALLET, "to": to, "data": data}, "latest"]), None
    # rpc returns result directly
    return res

def eth_call(to, data):
    r = httpx.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": "eth_call",
                              "params": [{"from": WALLET, "to": to, "data": data}, "latest"]}, timeout=25)
    j = r.json()
    if "error" in j:
        return None
    return j.get("result")

def dec(res, kind="uint"):
    if not res or res == "0x":
        return None
    try:
        if kind == "bool":
            return int(res, 16) != 0
        return int(res, 16)
    except Exception:
        return None

out = {}

# sidecoo
ca = "0x409cfe3747f1ac20f267b50bcbb6a4e9406da3a8"
ids = held_token_ids(ca)
sd = {"ids": ids}
per = {}
for tid in ids:
    d = {}
    st = eth_call(ca, sel("isSeal(uint256)") + hex(tid)[2:].rjust(64, "0"))
    d["isSeal"] = dec(st, "bool")
    st = eth_call(ca, sel("tierOf(uint256)") + hex(tid)[2:].rjust(64, "0"))
    d["tierOf"] = dec(st)
    st = eth_call(ca, sel("pointsOf(bytes32)") + "0" * 64)
    d["pointsOf_0"] = dec(st)
    per[str(tid)] = d
sd["per_token"] = per
out["sidecoo"] = sd

# Agent Eggs
ca = "0x4a9a9b15b3b9eb3c574c9d6a1bb9999c03982b90"
ids = held_token_ids(ca)
ae = {"ids": ids}
per = {}
for tid in ids:
    d = {}
    for fname in ("hatchStatusOf", "incubationEndsAt", "variantOf", "rarityOf"):
        st = eth_call(ca, sel(f"{fname}(uint256)") + hex(tid)[2:].rjust(64, "0"))
        d[fname] = dec(st)
    per[str(tid)] = d
ae["per_token"] = per
out["agent_eggs"] = ae

print(json.dumps(out, indent=1, default=str))
