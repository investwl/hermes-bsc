#!/usr/bin/env python3.12
"""One-shot NFT follow-up + value check. Read-only.

For every NFT the wallet holds on BSC:
  - lists held token ids (enumerable or via Transfer log decode)
  - probes the contract ABI for follow-up actions still available:
      REWARD_CLAIMABLE (pending/claimable reward in a token)
      FREE_MINT_AVAILABLE (free mint quota left, price==0)
      PAID_MINT_AVAILABLE (paid mint slots left, price>0)
      EGG_HATCHABLE (incubation done / hatch requested)
      STAKED (token staked — check unstake/claim)
      BURN_SYSTEM / REVEAL_PENDING / SEALED_COUNT
  - classifies value: secondary-market activity (on-chain Transfer from != 0x0),
    mint price, and claimable reward token amount + USD if a DEX price exists.

NEVER mints/claims/burns/stakes. Reports only. Output is ready to paste.
"""
import json
import os
import sys
import time
import httpx
from Crypto.Hash import keccak

RPC = "https://bsc-rpc.publicnode.com"
WALLET = "0x1b8cdB9e482f64D016A9DD8cCE82B8258681bB8b"
STATE = os.path.expanduser("~/.hermes/skills/nft-followup/state")
ABI_CACHE = os.path.join(STATE, "abis.json")
# Reuse the portfolio skill's already-cached secondary-activity scan (fresh 24h)
ACT_CACHE = os.path.expanduser("~/.hermes/skills/portfolio/state/nft_activity.json")
TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
FROM_BLOCK = 131400000
CACHE_TTL = 86400
# contracts with known ABI-fetch failures (no verified source) — skipped
SKIP_NO_ABI = True

def sel(sig):
    k = keccak.new(digest_bits=256); k.update(sig.encode()); return "0x" + k.hexdigest()[:8]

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

def rpc(method, params, timeout=25):
    try:
        r = httpx.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": method,
                                  "params": params}, timeout=timeout)
        j = r.json()
        if "error" in j:
            return None
        return j.get("result")
    except Exception:
        return None

def batch_call(calls):
    payload = []
    for i, (to, data) in enumerate(calls):
        payload.append({"jsonrpc": "2.0", "id": i, "method": "eth_call",
                        "params": [{"from": WALLET, "to": to, "data": data}, "latest"]})
    out = {}
    for start in range(0, len(payload), 120):
        chunk = payload[start:start+120]
        try:
            r = httpx.post(RPC, json=chunk, timeout=40)
            for resp in r.json():
                i = resp.get("id")
                if i is None:
                    continue
                out[i] = resp.get("result")
        except Exception:
            pass
    return {calls[i][0]: calls[i][1] for i in range(len(calls))} if False else out, calls

def load_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return default

def save_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(obj, f)

def get_abi(ca):
    cache = load_json(ABI_CACHE, {})
    if ca in cache:
        return cache[ca]
    try:
        r = httpx.get(f"https://sourcify.dev/server/v2/contract/56/{ca}?fields=abi", timeout=25)
        abi = r.json().get("abi") or [] if r.status_code == 200 else []
    except Exception:
        abi = []
    cache[ca] = abi
    save_json(ABI_CACHE, cache)
    return abi

def secondary_activity(ca):
    """(secondary_tx, mints) via Transfer from != 0x0, cached 24h."""
    cache = load_json(ACT_CACHE, {})
    ent = cache.get(ca)
    if ent and time.time() - ent.get("ts", 0) < CACHE_TTL:
        return ent.get("secondary", 0), ent.get("mints", 0)
    sec = mints = 0
    try:
        latest = int(rpc("eth_blockNumber", []), 16)
        b = max(FROM_BLOCK, latest - 400000)
        while b < latest:
            to = min(b + 20000, latest)
            logs = rpc("eth_getLogs", [{"address": ca, "topics": [TRANSFER_TOPIC],
                                        "fromBlock": hex(b), "toBlock": hex(to)}])
            if logs:
                for L in logs:
                    frm = "0x" + L["topics"][1][-40:]
                    if frm == "0x" + "0" * 40:
                        mints += 1
                    else:
                        sec += 1
            b = to + 1
    except Exception:
        pass
    cache[ca] = {"secondary": sec, "mints": mints, "ts": time.time()}
    save_json(ACT_CACHE, cache)
    return sec, mints

def dex_price(token):
    try:
        r = httpx.get(f"https://api.geckoterminal.com/api/v2/simple/networks/bsc/token_price/{token}", timeout=15)
        d = r.json()
        return float(d["data"]["attributes"]["token_prices"][token.lower()])
    except Exception:
        return None

def held_ids(ca, bal):
    ids = []
    for i in range(min(bal, 12)):
        res = rpc("eth_call", [{"from": WALLET, "to": ca,
                                "data": sel("tokenOfOwnerByIndex(address,uint256)") +
                                WALLET[2:].lower().rjust(64, "0") + hex(i)[2:].rjust(64, "0")}, "latest"])
        v = dec(res)
        if v is None:
            break
        ids.append(v)
    return ids

def main():
    # 1) discover NFT contracts from tx history (decimals==0 receive)
    import subprocess
    def baw(*args):
        try:
            out = subprocess.run(["baw", *args, "--json"], capture_output=True,
                                 text=True, timeout=60).stdout
            return json.loads(out)
        except Exception:
            return {}
    seen = {}
    hist = baw("wallet", "tx-history", "--size", "100").get("data", {}) or {}
    for tx in hist.get("transactions") or []:
        for h in tx.get("txHashList") or []:
            if h.get("binanceChainId") != "56":
                continue
            for r in (h.get("instructions") or {}).get("receive") or []:
                ti = r.get("tokenInfo") or {}
                ca = ti.get("contractAddress")
                if ca and ti.get("decimals") == 0:
                    seen[ca] = ti.get("symbol") or "ERC721"

    # 2) balances in one batch
    bal_calls = [(ca, sel("balanceOf(address)") + WALLET[2:].lower().rjust(64, "0"))
                 for ca in seen]
    payload = []
    for i, (to, data) in enumerate(bal_calls):
        payload.append({"jsonrpc": "2.0", "id": i, "method": "eth_call",
                        "params": [{"from": WALLET, "to": to, "data": data}, "latest"]})
    bals = {}
    try:
        r = httpx.post(RPC, json=payload, timeout=40)
        for resp in r.json():
            bals[bal_calls[resp.get("id")][0]] = dec(resp.get("result")) or 0
    except Exception:
        pass

    # 3) name via batch
    ncall = [(ca, sel("name()")) for ca, b in bals.items() if b > 0]
    payload = []
    for i, (to, data) in enumerate(ncall):
        payload.append({"jsonrpc": "2.0", "id": i, "method": "eth_call",
                        "params": [{"from": WALLET, "to": to, "data": data}, "latest"]})
    names = {}
    try:
        r = httpx.post(RPC, json=payload, timeout=40)
        for resp in r.json():
            res = resp.get("result")
            if res:
                raw = bytes.fromhex(res[2:])
                ln = int.from_bytes(raw[32:64], "big")
                if 0 < ln <= 200:
                    names[ncall[resp.get("id")][0]] = raw[64:64+ln].decode("utf-8", "ignore").strip("\x00")
    except Exception:
        pass

    # 4) per-contract probe
    results = []
    for ca, bal in bals.items():
        if bal <= 0:
            continue
        name = names.get(ca) or seen.get(ca) or "ERC721"
        abi = get_abi(ca)
        fns = set(f.get("name", "").lower() for f in abi if f.get("type") == "function")
        ids = held_ids(ca, bal)
        rec = {"ca": ca, "name": name, "balance": bal, "ids": ids, "actions": [], "value": {}}

        # views present in ABI
        views = {
            "mintOpen": sel("mintOpen()"), "saleActive": sel("saleActive()"),
            "price": sel("price()"), "mintPrice": sel("mintPrice()"),
            "freeLeft": sel("freeLeft(address)"), "freeFor": sel("freeFor(address)"),
            "freeUsed": sel("freeUsed(address)"),
            "freeMintedPerWallet": sel("freeMintedPerWallet(address)"),
            "mintedPerWallet": sel("mintedPerWallet(address)"),
            "mintsLeft": sel("mintsLeft(address)"),
            "canFreeMint": sel("canFreeMint(address)"),
            "freeRemaining": sel("freeRemaining()"),
            "remainingFreeSupply": sel("remainingFreeSupply()"),
            "pendingOf": sel("pendingOf(address)"), "pendingRewards": sel("pendingRewards(address)"),
            "claimableOf": sel("claimableOf(address)"), "debtOf": sel("debtOf(address)"),
            "earned": sel("earned(address)"), "rewardOf": sel("rewardOf(address)"),
            "claimRemainder": sel("claimRemainder()"), "poolAvailable": sel("poolAvailable()"),
            "burned": sel("burned(address)"), "burnedCount": sel("burnedCount()"),
            "revealState": sel("revealState()"), "revealed": sel("revealed()"),
            "sealedCount": sel("sealedCount()"), "saleEnded": sel("saleEnded()"),
            "claimOpen": sel("claimOpen()"), "claimedAmount": sel("claimedAmount(address)"),
            "maxFreePerWallet": sel("maxFreePerWallet()"), "nextId": sel("nextId()"),
            "totalMinted": sel("totalMinted()"), "remainingSupply": sel("remainingSupply()"),
            "incubationDuration": sel("incubationDuration()"),
        }
        vcalls = []
        for key, sig in views.items():
            if key.lower() not in fns:
                continue
            addr_arg = key in ("freeLeft", "freeFor", "freeUsed", "freeMintedPerWallet",
                               "mintedPerWallet", "mintsLeft", "canFreeMint", "pendingOf",
                               "pendingRewards", "claimableOf", "debtOf", "earned",
                               "rewardOf", "burned", "claimedAmount")
            data = sig + (WALLET[2:].lower().rjust(64, "0") if addr_arg else "")
            vcalls.append((key, data))
        payload = []
        for i, (key, data) in enumerate(vcalls):
            payload.append({"jsonrpc": "2.0", "id": i, "method": "eth_call",
                            "params": [{"from": WALLET, "to": ca, "data": data}, "latest"]})
        svals = {}
        try:
            r = httpx.post(RPC, json=payload, timeout=40)
            for resp in r.json():
                svals[vcalls[resp.get("id")][0]] = dec(resp.get("result"))
        except Exception:
            pass

        # classify actions
        acts = []
        # PassAgentX claimableOf returns tuple(ids[], unclaimed[], amount) — decode properly
        if ca.lower() == "0x08b1a979dd997492eecc010fe986ea2e2925e620" and "claimableof" in fns:
            res = rpc("eth_call", [{"from": WALLET, "to": ca,
                                    "data": sel("claimableOf(address)") + WALLET[2:].lower().rjust(64, "0")}, "latest"])
            if res:
                raw = bytes.fromhex(res[2:])
                def word(i): return int.from_bytes(raw[i*32:(i+1)*32], "big")
                ids_off, unc_off, amt_off = word(0), word(1), word(2)
                ids_len = word(ids_off // 32)
                claim_ids = [word(ids_off // 32 + 1 + j) for j in range(ids_len)]
                amount = word(amt_off // 32)
                if amount > 0:
                    rec["claim_ids"] = claim_ids
                    acts.append(("REWARD_CLAIMABLE", "claimableOf", amount, "ids=" + str(claim_ids)))
        # sidecoo: status(address) gives live freeLeft/paidLeft/points
        elif ca.lower() == "0x409cfe3747f1ac20f267b50bcbb6a4e9406da3a8" and "status" in fns:
            res = rpc("eth_call", [{"from": WALLET, "to": ca,
                                    "data": sel("status(address)") + WALLET[2:].lower().rjust(64, "0")}, "latest"])
            if res:
                raw = bytes.fromhex(res[2:])
                def word(i): return int.from_bytes(raw[i*32:(i+1)*32], "big")
                free_left = word(7); paid_left = word(9); points = word(12)
                rec["sidecoo"] = {"freeLeft": free_left, "paidLeft": paid_left, "points": points}
                if paid_left > 0:
                    acts.append(("PAID_MINT_AVAILABLE", "paidLeft", paid_left, 0))
                if points > 0:
                    acts.append(("REWARD_CLAIMABLE", "points", points))
        # Shardblade: isStaking(address) + pendingRewards(address) are address-scoped
        elif ca.lower() == "0x22984f428bb8f6f070a66b1752912240050a67db":
            res = rpc("eth_call", [{"from": WALLET, "to": ca,
                                    "data": sel("isStaking(address)") + WALLET[2:].lower().rjust(64, "0")}, "latest"])
            staked = dec(res, "bool")
            res = rpc("eth_call", [{"from": WALLET, "to": ca,
                                    "data": sel("pendingRewards(address)") + WALLET[2:].lower().rjust(64, "0")}, "latest"])
            pend = dec(res)
            if staked:
                acts.append(("STAKED", "isStaking", True))
            if pend and pend > 0:
                acts.append(("REWARD_CLAIMABLE", "pendingRewards", pend))
        else:
            for k in ("pendingOf", "pendingRewards", "claimableOf", "debtOf", "earned",
                      "rewardOf", "claimRemainder", "poolAvailable"):
                if isinstance(svals.get(k), int) and svals[k] > 0:
                    acts.append(("REWARD_CLAIMABLE", k, svals[k]))
                    break
        open_mint = svals.get("mintOpen") or svals.get("saleActive")
        if open_mint and not svals.get("saleEnded"):
            free_found = False
            for k in ("freeLeft", "freeFor", "freeRemaining", "remainingFreeSupply"):
                if isinstance(svals.get(k), int) and svals[k] > 0:
                    acts.append(("FREE_MINT_AVAILABLE", k, svals[k]))
                    free_found = True
                    break
            if svals.get("canFreeMint") and not free_found:
                acts.append(("FREE_MINT_AVAILABLE", "canFreeMint", True))
            paid = svals.get("price") or svals.get("mintPrice")
            ml = svals.get("mintsLeft")
            if ml and ml > 0:
                acts.append(("PAID_MINT_AVAILABLE", "mintsLeft", ml, paid))
        if svals.get("burnedCount"):
            acts.append(("BURN_SYSTEM_ACTIVE", "burnedCount", svals["burnedCount"]))
        if isinstance(svals.get("burned"), int) and svals["burned"] > 0:
            acts.append(("BURN_REWARD", "burned", svals["burned"]))
        if svals.get("sealedCount"):
            acts.append(("SEALED_COUNT", "sealedCount", svals["sealedCount"]))
        if svals.get("revealState") == 0:
            acts.append(("REVEAL_PENDING", "revealState", 0))
        if svals.get("revealed") is False:
            acts.append(("REVEAL_PENDING", "revealed", False))

        # per-token: staking / hatch (only if enumerable ids found)
        for tid in ids:
            td = {}
            if "isstaking" in fns:
                res = rpc("eth_call", [{"from": WALLET, "to": ca,
                                        "data": sel("isStaking(address)") + WALLET[2:].lower().rjust(64, "0")}, "latest"])
                td["isStaking"] = dec(res, "bool")
            if "hatchstatusof" in fns:
                res = rpc("eth_call", [{"from": WALLET, "to": ca,
                                        "data": sel("hatchStatusOf(uint256)") + hex(tid)[2:].rjust(64, "0")}, "latest"])
                td["hatchStatusOf"] = dec(res)
            if "incubationendsat" in fns:
                res = rpc("eth_call", [{"from": WALLET, "to": ca,
                                        "data": sel("incubationEndsAt(uint256)") + hex(tid)[2:].rjust(64, "0")}, "latest"])
                td["incubationEndsAt"] = dec(res)
            if td.get("isStaking"):
                acts.append(("STAKED", "id", tid))
            hs = td.get("hatchStatusOf")
            if hs is not None and hs not in (2, 3, 4):
                acts.append(("EGG_HATCHABLE", "id", tid, hs))
            ie = td.get("incubationEndsAt")
            if ie is not None and time.time() * 1000 > ie:
                acts.append(("EGG_HATCHABLE", "id", tid, "incubation done"))
            if td:
                rec["per_token"] = td

        rec["actions"] = acts

        # value
        sec, mints = secondary_activity(ca)
        rec["value"]["secondary_tx"] = sec
        rec["value"]["mints"] = mints
        mp = svals.get("price") or svals.get("mintPrice")
        if mp:
            rec["value"]["mint_price_wei"] = mp
        # reward token USD
        if "TOKEN" in fns:
            res = rpc("eth_call", [{"from": WALLET, "to": ca, "data": sel("TOKEN()")}, "latest"])
            rt = dec(res, "addr")
            if rt:
                px = dex_price(rt)
                if px:
                    amt = None
                    for k in ("pendingOf", "claimableOf", "rewardOf", "poolAvailable"):
                        if isinstance(svals.get(k), int) and svals[k] > 0:
                            amt = svals[k]
                            break
                    if amt:
                        rec["value"]["reward_token"] = rt
                        rec["value"]["reward_usd"] = amt / 1e18 * px
                        rec["value"]["reward_amount"] = amt / 1e18
        results.append(rec)

    # 5) print report
    bnb_usd = 695.0
    try:
        r = httpx.get("https://api.binance.com/api/v3/ticker/price?symbol=BNBUSDT",
                      headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
        bnb_usd = float(r.json().get("price") or 695.0)
    except Exception:
        pass

    print(f"**Wallet:** `{WALLET}`")
    print(f"**NFT terdeteksi:** {len(results)} koleksi")
    print()
    for rec in results:
        print(f"**{rec['name']}**")
        print(f"- kontrak: `{rec['ca']}` | punya {rec['balance']}" +
              (f" | id: {rec['ids']}" if rec['ids'] else ""))
        a = rec["actions"]
        if a:
            desc = []
            for act in a:
                if act[0] == "REWARD_CLAIMABLE":
                    extra = f" ({act[3]})" if len(act) > 3 else ""
                    desc.append(f"⚠️ Reward bisa di-claim ({act[1]}={act[2]}{extra})")
                elif act[0] == "FREE_MINT_AVAILABLE":
                    desc.append(f"🎁 Free mint tersisa ({act[1]}={act[2]})")
                elif act[0] == "PAID_MINT_AVAILABLE":
                    price = act[3] if len(act) > 3 else None
                    ps = f" @ {price/1e18:.6f} BNB (≈${price/1e18*bnb_usd:,.2f})" if price else ""
                    desc.append(f"💰 Paid mint tersisa {act[2]}x{ps}")
                elif act[0] == "EGG_HATCHABLE":
                    desc.append(f"🥚 Egg bisa di-hatch (id {act[2]})")
                elif act[0] == "STAKED":
                    desc.append(f"🔒 Token di-stake (id {act[2]}) — cek unstake/claim")
                elif act[0] == "BURN_SYSTEM_ACTIVE":
                    desc.append(f"🔥 Sistem burn aktif")
                elif act[0] == "BURN_REWARD":
                    desc.append(f"🔥 Reward burn tersedia")
                elif act[0] == "SEALED_COUNT":
                    desc.append(f"📦 Seal: {act[2]} (cek reveal/claim)")
                elif act[0] == "REVEAL_PENDING":
                    desc.append(f"🎴 Reveal tertunda")
            print("- " + "\n- ".join(desc))
        else:
            print("- ✅ Tidak ada aksi lanjutan terdeteksi")
        v = rec["value"]
        val = []
        if v.get("secondary_tx"):
            val.append(f"{v['secondary_tx']} tx sekunder (pasar hidup)")
        if v.get("mint_price_wei"):
            wei = v["mint_price_wei"]
            val.append(f"mint price {wei/1e18:.6f} BNB (≈${wei/1e18*bnb_usd:,.2f})")
        if v.get("reward_usd"):
            val.append(f"reward {v['reward_amount']:.2f} token ≈${v['reward_usd']:,.2f}")
        if val:
            print("- value: " + " | ".join(val))
        else:
            print("- value: belum ada pasar sekunder terkonfirmasi (floor perlu dibuka di Element/browser)")
        print()

    print(f"Kurs BNB/USD ≈ ${bnb_usd:,.2f}")

if __name__ == "__main__":
    main()
