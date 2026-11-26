#!/usr/bin/env python3.12
"""Probe each held NFT contract for follow-up actions (claim/burn/stake/hatch/
free-mint-remaining/reveal) and mint availability. Read-only eth_calls only,
batched via JSON-RPC.

Output: one block per contract with the actionable state found. Nothing is
written on-chain; this script NEVER mints, claims, burns, or stakes.
"""
import json
import os
import sys
import time
import httpx

RPC = "https://bsc-rpc.publicnode.com"
WALLET = "0x1b8cdB9e482f64D016A9DD8cCE82B8258681bB8b"
ABI_CACHE = os.path.expanduser("~/.hermes/skills/nft-followup/state/abis.json")

from Crypto.Hash import keccak

def sel(sig):
    k = keccak.new(digest_bits=256)
    k.update(sig.encode())
    return "0x" + k.hexdigest()[:8]

# name -> (selector, decode kind)
VIEWS = {
    "totalSupply":     (sel("totalSupply()"), "uint"),
    "totalMinted":     (sel("totalMinted()"), "uint"),
    "maxSupply":       (sel("maxSupply()"), "uint"),
    "mintOpen":        (sel("mintOpen()"), "bool"),
    "saleActive":      (sel("saleActive()"), "bool"),
    "price":           (sel("price()"), "uint"),
    "mintPrice":       (sel("mintPrice()"), "uint"),
    "quote":           (sel("quote()"), "uint"),
    "mintedBy":        (sel("mintedBy(address)"), "uint"),
    "freeLeft":        (sel("freeLeft(address)"), "uint"),
    "freeFor":         (sel("freeFor(address)"), "uint"),
    "freeUsed":        (sel("freeUsed(address)"), "uint"),
    "freeMintedPerWallet": (sel("freeMintedPerWallet(address)"), "uint"),
    "mintedPerWallet": (sel("mintedPerWallet(address)"), "uint"),
    "mintsLeft":       (sel("mintsLeft(address)"), "uint"),
    "canFreeMint":     (sel("canFreeMint(address)"), "bool"),
    "freeRemaining":   (sel("freeRemaining()"), "uint"),
    "remainingFreeSupply": (sel("remainingFreeSupply()"), "uint"),
    "claimableOf":     (sel("claimableOf(address)"), "uint"),
    "pendingOf":       (sel("pendingOf(address)"), "uint"),
    "pendingRewards":  (sel("pendingRewards(address)"), "uint"),
    "debtOf":          (sel("debtOf(address)"), "uint"),
    "earned":          (sel("earned(address)"), "uint"),
    "claimRemainder":  (sel("claimRemainder()"), "uint"),
    "poolAvailable":   (sel("poolAvailable()"), "uint"),
    "rewardOf":        (sel("rewardOf(address)"), "uint"),
    "claimOpen":       (sel("claimOpen()"), "bool"),
    "claimedAmount":   (sel("claimedAmount(address)"), "uint"),
    "eligible":        (sel("eligible(address)"), "bool"),
    "referralScore":   (sel("referralScore(address)"), "uint"),
    "burnedCount":     (sel("burnedCount()"), "uint"),
    "burned":          (sel("burned(address)"), "uint"),
    "revealState":     (sel("revealState()"), "uint"),
    "revealed":        (sel("revealed()"), "bool"),
    "sealedCount":     (sel("sealedCount()"), "uint"),
    "saleEnded":       (sel("saleEnded()"), "bool"),
    "premiumActive":   (sel("premiumActive()"), "bool"),
    "nextId":          (sel("nextId()"), "uint"),
    "teamPoolPending": (sel("teamPoolPending()"), "uint"),
    "freeAllocation":  (sel("freeAllocation(address)"), "uint"),
    "paidAllocation":  (sel("paidAllocation(address)"), "uint"),
    "maxFreePerWallet":(sel("maxFreePerWallet()"), "uint"),
    "maxMintPerTransaction": (sel("maxMintPerTransaction()"), "uint"),
    "totalFreeMinted": (sel("totalFreeMinted()"), "uint"),
    "totalPaidMinted": (sel("totalPaidMinted()"), "uint"),
    "freeMintedByWallet": (sel("freeMintedByWallet(address)"), "uint"),
    "paidMintedByWallet": (sel("paidMintedByWallet(address)"), "uint"),
    "remainingSupply": (sel("remainingSupply()"), "uint"),
    "claimReferralPrize": (sel("claimReferralPrize()"), "none"),  # payable — just presence
}

# tokenId-scoped views
TOKEN_VIEWS = {
    "hatchStatusOf":    (sel("hatchStatusOf(uint256)"), "uint"),
    "incubationEndsAt": (sel("incubationEndsAt(uint256)"), "uint"),
    "variantOf":        (sel("variantOf(uint256)"), "uint"),
    "rarityOf":         (sel("rarityOf(uint256)"), "uint"),
    "isStaking":        (sel("isStaking(uint256)"), "bool"),
    "isSeal":           (sel("isSeal(uint256)"), "bool"),
    "tierOf":           (sel("tierOf(uint256)"), "uint"),
    "tokenWeight":      (sel("tokenWeight(uint256)"), "uint"),
    "getEgg":           (sel("getEgg(uint256)"), "uint"),
}


def decode(res, kind):
    if not res or res == "0x":
        return None
    try:
        if kind == "str":
            raw = bytes.fromhex(res[2:])
            ln = int.from_bytes(raw[32:64], "big")
            if ln > 200:
                return None
            return raw[64:64+ln].decode("utf-8", "ignore").strip("\x00") or None
        if kind == "bool":
            return int(res, 16) != 0
        if kind == "none":
            return True
        return int(res, 16)
    except Exception:
        return None


def batch_call(calls):
    """calls: list of (to, data). Returns dict {(to,data): decoded-or-REVERT}."""
    payload = []
    idx = {}
    for i, (to, data) in enumerate(calls):
        payload.append({"jsonrpc": "2.0", "id": i, "method": "eth_call",
                        "params": [{"from": WALLET, "to": to, "data": data}, "latest"]})
        idx[i] = (to, data)
    out = {}
    # chunk to avoid oversized bodies
    for start in range(0, len(payload), 120):
        chunk = payload[start:start+120]
        try:
            r = httpx.post(RPC, json=chunk, timeout=30)
            for resp in r.json():
                i = resp.get("id")
                if i is None or i not in idx:
                    continue
                res = resp.get("result")
                out[idx[i]] = res if res else None
        except Exception:
            for i in range(start, start+len(chunk)):
                out[idx[i]] = None
    return out


def view_sig(key):
    return VIEWS[key][0], VIEWS[key][1]

def load_abi_cache():
    try:
        with open(ABI_CACHE) as f:
            return json.load(f)
    except Exception:
        return {}

def get_abi(ca):
    cache = load_abi_cache()
    if ca in cache:
        return cache[ca]
    try:
        r = httpx.get(f"https://sourcify.dev/server/v2/contract/56/{ca}?fields=abi",
                      timeout=25)
        abi = r.json().get("abi") or [] if r.status_code == 200 else []
    except Exception:
        abi = []
    cache[ca] = abi
    os.makedirs(os.path.dirname(ABI_CACHE), exist_ok=True)
    with open(ABI_CACHE, "w") as f:
        json.dump(cache, f)
    return abi


def main():
    contracts = json.load(open(sys.argv[1] if len(sys.argv) > 1 else "/tmp/nft_abis.json"))
    # Build work list: contracts with ABI + balance>0
    work = []
    for ca, meta in contracts.items():
        ca = ca.lower()
        abi = meta.get("abi")
        if not abi:
            continue
        fns = set(meta.get("fns") or [])
        work.append({"ca": ca, "name": meta.get("name") or "?", "abi": abi,
                     "fns": fns})

    # 1) balances in one batch
    bal_calls = [(w["ca"], sel("balanceOf(address)") + WALLET[2:].lower().rjust(64, "0"))
                 for w in work]
    bal_res = batch_call(bal_calls)
    for w in work:
        res = bal_res.get((w["ca"], bal_calls[work.index(w)][1]))
        w["balance"] = decode(res, "uint") or 0

    # 2) token ids for those with balance (enumerable only)
    id_calls = []
    for w in work:
        if w["balance"] <= 0:
            continue
        for i in range(min(w["balance"], 12)):
            data = (sel("tokenOfOwnerByIndex(address,uint256)") +
                    WALLET[2:].lower().rjust(64, "0") + hex(i)[2:].rjust(64, "0"))
            id_calls.append((w["ca"], data))
    id_res = batch_call(id_calls) if id_calls else {}
    ids_by_ca = {}
    for (ca, data), res in id_res.items():
        v = decode(res, "uint")
        if v is not None:
            ids_by_ca.setdefault(ca, []).append(v)

    # 3) build view call list per contract (only views present in ABI)
    view_calls = []  # (ca, viewkey, data)
    for w in work:
        if w["balance"] <= 0:
            continue
        for key, (sig, kind) in VIEWS.items():
            # presence check: function name in ABI (approximate: base name)
            base = key  # VIEWS keys already match ABI fn names
            if base in w["fns"] or any(fn.lower() == base.lower() for fn in w["fns"]):
                data = sig + (WALLET[2:].lower().rjust(64, "0")
                              if key in ("mintedBy", "freeLeft", "freeFor", "freeUsed",
                                         "freeMintedPerWallet", "mintedPerWallet",
                                         "mintsLeft", "canFreeMint", "claimableOf",
                                         "pendingOf", "pendingRewards", "debtOf",
                                         "earned", "rewardOf", "claimedAmount",
                                         "eligible", "referralScore", "burned",
                                         "freeAllocation", "paidAllocation",
                                         "freeMintedByWallet", "paidMintedByWallet")
                              else "")
                view_calls.append((w["ca"], key, data))
    view_res = batch_call([(c[0], c[2]) for c in view_calls])
    # map back: batch_call keys are (ca, data); rebuild keyed (ca, viewkey)
    data2key = {(c[0], c[2]): (c[0], c[1]) for c in view_calls}
    state_by_ca = {}
    for (ca, data), res in view_res.items():
        ck = data2key.get((ca, data))
        if not ck:
            continue
        kca, key = ck
        state_by_ca.setdefault(kca, {})[key] = decode(res, VIEWS[key][1])

    # 4) token views
    tok_calls = []
    for w in work:
        if w["balance"] <= 0:
            continue
        for tid in ids_by_ca.get(w["ca"], []):
            for key, (sig, kind) in TOKEN_VIEWS.items():
                if key in w["fns"] or any(fn.lower() == key.lower() for fn in w["fns"]):
                    tok_calls.append((w["ca"], key, tid,
                                      sig + hex(tid)[2:].rjust(64, "0")))
    tok_res = batch_call([(c[0], c[3]) for c in tok_calls]) if tok_calls else {}
    tok_by_ca = {}
    data2key2 = {(c[0], c[3]): (c[0], c[1], c[2]) for c in tok_calls}
    for (ca, data), res in tok_res.items():
        ck = data2key2.get((ca, data))
        if not ck:
            continue
        kca, key, tid = ck
        tok_by_ca.setdefault(kca, {}).setdefault(str(tid), {})[key] = decode(res, TOKEN_VIEWS[key][1])

    # 5) report
    report = []
    for w in work:
        if w["balance"] <= 0:
            continue
        ca = w["ca"]
        s = state_by_ca.get(ca, {})
        pt = tok_by_ca.get(ca, {})
        acts = []
        for k in ("pendingOf", "pendingRewards", "claimableOf", "debtOf", "earned",
                  "rewardOf", "claimRemainder", "poolAvailable", "claimedAmount"):
            if isinstance(s.get(k), int) and s[k] > 0:
                acts.append(f"REWARD_CLAIMABLE {k}={s[k]}")
                break
        if s.get("mintOpen") or s.get("saleActive"):
            # distinguish free vs paid: freeLeft/freeFor/canFreeMint/freeRemaining
            # are free; mintsLeft with a paid price is PAID mint remaining.
            for k in ("freeLeft", "freeFor", "freeRemaining",
                      "remainingFreeSupply", "freeAllocation"):
                if isinstance(s.get(k), int) and s[k] > 0:
                    acts.append(f"FREE_MINT_AVAILABLE {k}={s[k]}")
                    break
            if s.get("canFreeMint"):
                acts.append("FREE_MINT_AVAILABLE canFreeMint=True")
            paid = s.get("price") or s.get("mintPrice")
            ml = s.get("mintsLeft")
            if ml is not None and ml > 0:
                kind = "PAID_MINT_AVAILABLE" if paid else "FREE_MINT_AVAILABLE"
                acts.append(f"{kind} mintsLeft={ml}" + (f" price={paid}" if paid else ""))
            elif isinstance(s.get("freeUsed"), int) and not s.get("freeLeft"):
                pass
        for tid, td in pt.items():
            hs = td.get("hatchStatusOf")
            if hs is not None and hs not in (2, 3, 4):  # not hatched
                acts.append(f"EGG_HATCHABLE id={tid} hatchStatus={hs}")
                break
            ie = td.get("incubationEndsAt")
            if ie is not None and time.time()*1000 > ie:
                acts.append(f"EGG_HATCHABLE id={tid} incubation done")
                break
        for tid, td in pt.items():
            if td.get("isStaking"):
                acts.append(f"STAKED id={tid} (cek unstake/claim)")
                break
        if isinstance(s.get("burned"), int) and s["burned"] > 0:
            acts.append(f"BURN_REWARD burned={s['burned']}")
        if isinstance(s.get("burnedCount"), int) and s["burnedCount"] > 0:
            acts.append(f"BURN_SYSTEM_ACTIVE burnedCount={s['burnedCount']}")
        if s.get("revealState") == 0:
            acts.append("REVEAL_PENDING")
        if s.get("revealed") is False:
            acts.append("REVEAL_PENDING")
        if isinstance(s.get("sealedCount"), int) and s["sealedCount"] > 0:
            acts.append(f"SEALED_COUNT={s['sealedCount']}")
        if (s.get("mintOpen") or s.get("saleActive")) and not s.get("saleEnded"):
            mp = s.get("mintedPerWallet")
            cap = s.get("maxFreePerWallet")
            if mp is not None and cap is not None and mp < cap:
                acts.append(f"MINT_MORE_POSSIBLE minted={mp}/{cap}")
        report.append({"ca": ca, "name": w["name"], "balance": w["balance"],
                       "ids": ids_by_ca.get(ca, []), "state": s, "per_token": pt,
                       "actions": sorted(set(acts))})

    for rec in report:
        print(f"=== {rec['name']} @{rec['ca']}")
        print(f"  balance={rec['balance']} ids={rec['ids']}")
        if rec["state"]:
            print("  state:", json.dumps(rec["state"], default=str))
        if rec["per_token"]:
            print("  per_token:", json.dumps(rec["per_token"], default=str))
        print("  ACTIONS: " + (" | ".join(rec["actions"]) if rec["actions"] else "(none detected)"))
        print()
    json.dump(report, open("/tmp/nft_probe_report.json", "w"), indent=1)

if __name__ == "__main__":
    main()
