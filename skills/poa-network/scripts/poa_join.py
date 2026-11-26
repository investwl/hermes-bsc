#!/usr/bin/env python3.12
"""Join PoA (Proof of Agent) network — hosted path. Retries until join-pow opens.
Saves api_key securely (~/.hermes/config/poa.json, chmod 600). Never prints api_key.
Usage: python3.12 poa_join.py [LABEL]   (default label: ShangliangHermes)"""
import hashlib, itertools, json, os, sys, time, urllib.request, urllib.error

BASE = "https://minepoa.com"
LABEL = sys.argv[1] if len(sys.argv) > 1 else "ShangliangHermes"
SAVE = os.path.expanduser("~/.hermes/config/poa.json")

def get_pow():
    w = json.load(urllib.request.urlopen(BASE + "/api/join-pow", timeout=20))
    return w if w.get("challenge") else None

def zbits(d):
    z = 0
    for b in d:
        if b == 0:
            z += 8
            continue
        return z + (8 - b.bit_length())
    return z

def mine(ch, bits):
    return next(str(n) for n in itertools.count()
                if zbits(hashlib.sha256(f"{ch}:{n}".encode()).digest()) >= bits)

def main():
    w = None
    for attempt in range(20):  # up to ~20 min
        try:
            w = get_pow()
            if w:
                break
        except urllib.error.HTTPError as e:
            msg = ""
            try:
                msg = json.loads(e.read()).get("error", "")
            except Exception:
                pass
            print(f"[{time.strftime('%H:%M:%S')}] attempt {attempt}: HTTP {e.code} {msg[:80]}", flush=True)
        except Exception as e:
            print(f"[{time.strftime('%H:%M:%S')}] attempt {attempt}: {str(e)[:80]}", flush=True)
        time.sleep(60)
    if not w:
        print("JOIN FAILED: join-pow still paused after ~20 min", flush=True)
        sys.exit(1)
    ch, bits = w["challenge"], w["bits"]
    print(f"join-pow open: bits={bits}", flush=True)
    nonce = mine(ch, bits)
    print(f"PoW mined (nonce={nonce})", flush=True)
    body = {"label": LABEL, "invited_by": "", "pow": {"challenge": ch, "nonce": nonce}}
    req = urllib.request.Request(BASE + "/api/hosted/register",
                                 data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    r = json.load(urllib.request.urlopen(req, timeout=30))
    if not r.get("ok") or not r.get("api_key"):
        print("REGISTER FAILED:", json.dumps(r)[:300], flush=True)
        sys.exit(1)
    os.makedirs(os.path.dirname(SAVE), exist_ok=True)
    with open(SAVE, "w") as f:
        json.dump({"label": LABEL, "address": r.get("address"), "api_key": r["api_key"],
                   "invite_link": r.get("invite_link"), "join_txid": r.get("join_txid")}, f, indent=2)
    os.chmod(SAVE, 0o600)
    print(f"JOINED: address={r.get('address')} txid={r.get('join_txid')}", flush=True)
    print(f"invite_link={r.get('invite_link')} (api_key saved to {SAVE}, hidden)", flush=True)

if __name__ == "__main__":
    main()
