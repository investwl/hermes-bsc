#!/usr/bin/env python3.12
"""Deep probe for special contracts where a generic uint decode is wrong.

Handles:
- PassAgentX 0x08b1...: claimableOf -> tuple(ids[], unclaimed[], amount); rewardOf(tokenId); TOKEN()
- Shardblade 0x2298...: isStaking(address), stakedTokens(address)->uint256[5], pendingRewards(address)
- sidecoo    0x409c...: isSeal(id), seal() presence, claim() presence, pointsOf
- SYMBOL     0x993c...: TOKEN() address, pending(id), decimals
- Agent Eggs 0x4a9a...: getEggs(address), hatchStatusOf, incubationEndsAt, getBalance
Read-only. Prints actionable state + USD value of claimable rewards where a
DEX price for the reward token is available.
"""
import json
import sys
import time
import httpx
from Crypto.Hash import keccak

RPC = "https://bsc-rpc.publicnode.com"
WALLET = "0x1b8cdB9e482f64D016A9DD8cCE82B8258681bB8b"

def sel(sig):
    k = keccak.new(digest_bits=256); k.update(sig.encode()); return "0x" + k.hexdigest()[:8]

def call(to, data, frm=WALLET):
    try:
        r = httpx.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": "eth_call",
                                  "params": [{"from": frm, "to": to, "data": data}, "latest"]},
                       timeout=25)
        j = r.json()
        if "error" in j:
            return ("REVERT", j["error"].get("message", "")[:120])
        return ("OK", j.get("result"))
    except Exception as e:
        return ("ERR", type(e).__name__)

def dec(res, kind="uint"):
    if not res or res == "0x":
        return None
    try:
        if kind == "bool":
            return int(res, 16) != 0
        if kind == "addr":
            return "0x" + res[-40:]
        return int(res, 16)
    except Exception:
        return None

def abi_of(ca):
    try:
        r = httpx.get(f"https://sourcify.dev/server/v2/contract/56/{ca}?fields=abi", timeout=25)
        return r.json().get("abi") or []
    except Exception:
        return []

def has_fn(ca, name):
    return any(f.get("type") == "function" and f.get("name") == name for f in abi_of(ca))

def dex_price(token):
    """GeckoTerminal BSC token price; returns USD float or None."""
    try:
        r = httpx.get(f"https://api.geckoterminal.com/api/v2/simple/networks/bsc/token_price/{token}",
                      timeout=15)
        d = r.json()
        return float(d["data"]["attributes"]["token_prices"][token.lower()])
    except Exception:
        return None

def token_decimals(token):
    st, res = call(token, sel("decimals()"))
    if st == "OK":
        return dec(res) or 18
    return 18

report = []

# ---- PassAgentX ----
ca = "0x08b1a979dd997492eecc010fe986ea2e2925e620"
st, res = call(ca, sel("claimableOf(address)") + WALLET[2:].lower().rjust(64, "0"))
entry = {"name": "PassAgentX", "ca": ca}
if st == "OK" and res:
    raw = bytes.fromhex(res[2:])
    # tuple(ids[], unclaimed[], amount): offsets[0]=0x20, offsets[1], offsets[2]
    def word(i):
        return int.from_bytes(raw[i*32:(i+1)*32], "big")
    ids_off = word(0); unc_off = word(1); amt_off = word(2)
    ids_len = word(ids_off // 32)
    ids = [word(ids_off // 32 + 1 + j) for j in range(ids_len)]
    unc_len = word(unc_off // 32)
    unc = [word(unc_off // 32 + 1 + j) for j in range(unc_len)]
    amount = word(amt_off // 32)
    entry["claimable_ids"] = ids
    entry["unclaimed_ids"] = unc
    entry["claimable_amount"] = amount
    # reward token
    st2, res2 = call(ca, sel("TOKEN()"))
    if st2 == "OK":
        rt = "0x" + res2[-40:]
        entry["reward_token"] = rt
        d = token_decimals(rt)
        px = dex_price(rt)
        entry["reward_decimals"] = d
        entry["reward_price_usd"] = px
        if amount and px:
            entry["reward_usd"] = amount / (10 ** d) * px
    # rewardOf per claimable id
    rw = {}
    for tid in ids:
        st3, res3 = call(ca, sel("rewardOf(uint256)") + hex(tid)[2:].rjust(64, "0"))
        if st3 == "OK":
            rw[str(tid)] = dec(res3)
    entry["rewardOf"] = rw
report.append(entry)

# ---- Shardblade ----
ca = "0x22984f428bb8f6f070a66b1752912240050a67db"
entry = {"name": "Shardblade Protocol", "ca": ca}
st, res = call(ca, sel("isStaking(address)") + WALLET[2:].lower().rjust(64, "0"))
entry["isStaking"] = dec(res, "bool") if st == "OK" else None
st, res = call(ca, sel("pendingRewards(address)") + WALLET[2:].lower().rjust(64, "0"))
entry["pendingRewards"] = dec(res) if st == "OK" else None
st, res = call(ca, sel("stakedTokens(address)") + WALLET[2:].lower().rjust(64, "0"))
if st == "OK" and res:
    raw = bytes.fromhex(res[2:])
    entry["stakedTokens"] = [int.from_bytes(raw[i*32:(i+1)*32], "big") for i in range(5)]
    entry["staked_total"] = sum(entry["stakedTokens"])
else:
    entry["stakedTokens"] = None
st, res = call(ca, sel("price()"))
entry["price"] = dec(res) if st == "OK" else None
report.append(entry)

# ---- sidecoo ----
ca = "0x409cfe3747f1ac20f267b50bcbb6a4e9406da3a8"
entry = {"name": "sidecoo Daily", "ca": ca}
st, res = call(ca, sel("balanceOf(address)") + WALLET[2:].lower().rjust(64, "0"))
bal = dec(res) if st == "OK" else 0
entry["balance"] = bal
# try tokenOfOwnerByIndex
ids = []
for i in range(min(bal, 12)):
    st, res = call(ca, sel("tokenOfOwnerByIndex(address,uint256)") +
                   WALLET[2:].lower().rjust(64, "0") + hex(i)[2:].rjust(64, "0"))
    if st == "OK" and res and res != "0x":
        ids.append(dec(res))
entry["ids"] = ids
# isSeal per id
seal_state = {}
for tid in ids:
    st, res = call(ca, sel("isSeal(uint256)") + hex(tid)[2:].rjust(64, "0"))
    if st == "OK":
        seal_state[str(tid)] = dec(res, "bool")
entry["isSeal"] = seal_state
# claim() no-arg — check if claimable via estimate? probe call (revert if nothing)
st, res = call(ca, sel("claim()"))
entry["claim_presence"] = has_fn(ca, "claim")
entry["seal_presence"] = has_fn(ca, "seal")
entry["reveal_presence"] = has_fn(ca, "reveal")
entry["sealedCount"] = None
st, res = call(ca, sel("sealedCount()"))
if st == "OK":
    entry["sealedCount"] = dec(res)
entry["revealCursor"] = None
st, res = call(ca, sel("revealCursor()"))
if st == "OK":
    entry["revealCursor"] = dec(res)
report.append(entry)

# ---- SYMBOL ----
ca = "0x993c822e7d9bbc75aa6b5095bd90a011ff38cf71"
entry = {"name": "SYMBOL", "ca": ca}
st, res = call(ca, sel("TOKEN()"))
rt = ("0x" + res[-40:]) if st == "OK" else None
entry["reward_token"] = rt
if rt:
    d = token_decimals(rt)
    px = dex_price(rt)
    entry["reward_decimals"] = d
    entry["reward_price_usd"] = px
st, res = call(ca, sel("pendingOf(address)") + WALLET[2:].lower().rjust(64, "0"))
pending = dec(res) if st == "OK" else None
entry["pendingOf"] = pending
if pending and rt:
    entry["pending_usd"] = pending / (10 ** d) * px if px else None
# per-id pending
st, res = call(ca, sel("pending(uint256)") + "1207".rjust(64, "0"))  # 4603 decimal
if st == "OK":
    entry["pending_id4603"] = dec(res)
report.append(entry)

# ---- Agent Eggs ----
ca = "0x4a9a9b15b3b9eb3c574c9d6a1bb9999c03982b90"
entry = {"name": "Agent Eggs", "ca": ca}
# find egg ids: try getEggs(address) or getBalance
for fname, sig in [("getEggs", "getEggs(address)"), ("getEggs", "getEggs()")]:
    if has_fn(ca, "getEggs"):
        args = WALLET[2:].lower().rjust(64, "0") if sig.endswith("(address)") else ""
        st, res = call(ca, sel(sig) + args)
        if st == "OK" and res and res != "0x":
            raw = bytes.fromhex(res[2:])
            n = int.from_bytes(raw[0:32], "big")
            eggs = [int.from_bytes(raw[32 + i*32: 64 + i*32], "big") for i in range(min(n, 12))]
            entry["eggs"] = eggs
            break
# per egg status
eggs = entry.get("eggs") or []
if not eggs:
    # try balanceOf then ownerOf? Eggs likely enumerable via tokenByIndex
    for i in range(6):
        st, res = call(ca, sel("tokenOfOwnerByIndex(address,uint256)") +
                       WALLET[2:].lower().rjust(64, "0") + hex(i)[2:].rjust(64, "0"))
        if st == "OK" and res and res != "0x":
            eggs.append(dec(res))
    entry["eggs"] = eggs
st, res = call(ca, sel("getBalance(address)") + WALLET[2:].lower().rjust(64, "0"))
entry["getBalance"] = dec(res) if st == "OK" else None
st, res = call(ca, sel("incubationDuration()"))
entry["incubationDuration"] = dec(res) if st == "OK" else None
hatch = {}
for e in eggs:
    d = {}
    for fname in ("hatchStatusOf", "incubationEndsAt", "variantOf", "rarityOf"):
        st, res = call(ca, sel(f"{fname}(uint256)") + hex(e)[2:].rjust(64, "0"))
        if st == "OK":
            d[fname] = dec(res)
    hatch[str(e)] = d
entry["hatch"] = hatch
report.append(entry)

print(json.dumps(report, indent=1, default=str))
json.dump(report, open("/tmp/nft_special_report.json", "w"), indent=1)
