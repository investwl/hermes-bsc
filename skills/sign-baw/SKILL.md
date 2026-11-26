---
name: sign-baw
version: 1.0.0
author: hermes-agent
license: MIT
description: Use when BAW needs QR sign-in or re-auth for new session.
---

# Binance Agentic Wallet Sign-In Workflow

Use this skill when Binance Agentic Wallet is not CONNECTED or a new session requires re-signing in.

## When to Use
- Any `baw` command fails with error code `10003002` / `SESSION_EXPIRED` ("Please log in first."), OR `10003000` / `NOT_LOGGED_IN` ("Not logged in") on a `contract-call preview`/`execute` — sessions expire silently and can surface mid-flow at the preview/execute step, not just on `wallet status`. Do not misread `NOT_LOGGED_IN` as a contract problem; re-auth and re-run preview+execute. Probe with `baw wallet agent-id --json` before any wallet operation
- Fresh session where wallet authentication state is unknown
- Owner needs to re-approve in Binance App

## Stale-status trap: verify SUCCESS but wallet status still UNCONNECTED
If `auth verify` returns `SUCCESS` but `baw wallet status` still reads `UNCONNECTED`,
do NOT make the owner re-scan immediately. Run `baw auth signin --json` again: if it
returns `ALREADY_CONNECTED`, the session actually landed and the status read just
lagged — proceed, no re-scan. Only a fresh QR (not `ALREADY_CONNECTED`) means the flow
truly died. `ALREADY_CONNECTED` is the cheap, correct confirmation; `wallet status` is
not authoritative during the few seconds after a successful verify.

## Verify a QR shown by a third-party site (legitimacy check)

Before approving a QR login that a third-party site (e.g. Delveria) displays, decode it and confirm it is Binance's:

```bash
zbarimg --quiet --raw /path/to/qr.png   # apt: sudo apt-get install -y zbar-tools
# must print: https://app.binance.com/uni-qr/<id>
curl -s -o /dev/null -w "http=%{http_code} final=%{url_effective}\n" -L \
  -A "Mozilla/5.0 (Linux; Android 10)" "https://app.binance.com/uni-qr/<id>"
# legit: 202 + final redirects to web3.binance.com/agent-login (never a foreign domain)
```

LEGIT if: decoded URL is `app.binance.com/uni-qr/*`, final redirect lands on `web3.binance.com/*`, and DNS resolves to Binance AWS IPs. Reject anything else. The pairing code shown next to the QR must match what the Binance app displays; mismatch = do NOT approve.

## Steps
1. Check current status: `baw wallet status --json` — if CONNECTED, stop.
2. Run `baw auth signin --json` to generate QR login session; capture FULL JSON output.
   - Output includes: `qrCodeId`, `expireAt` (unix ms), `urlForWeb` (QR link), `pairingCode`.
   - **Always use `--json`.** Without it `baw auth signin` BLOCKS waiting for the
     owner's scan (a foreground terminal call times out at ~180s and kills the
     session before the owner approves); with `--json` it prints the QR fields
     and exits immediately, so the session survives while the owner scans.
3. Present `urlForWeb` (QR link) and `pairingCode` to owner; owner approves in Binance App.
4. Verify with `baw auth verify --qrCodeId <qrCodeId from step 2> --json` until status SUCCESS.
5. Confirm connection: `baw wallet agent-id --json` — must return claimed=true with handle.
6. Ensure Developer Mode is enabled: `baw wallet settings --json` → `devMode.enabled=true` (required for contract-call preview).

## Example Output

**Step 2 — `baw auth signin --json`:**
```json
{
  "success": true,
  "data": {
    "qrCodeId": "bf930997-403d-4151-b96a-cf091eb64006",
    "expireAt": "1793855665171",
    "urlForWeb": "https://app.binance.com/uni-qr/RqcZBb3a",
    "pairingCode": "ab4c05"
  }
}
```

**Step 4 — `baw auth verify --qrCodeId <id> --json`:**
```json
{
  "success": true,
  "data": {
    "status": "SUCCESS"
  }
}
```

**Step 5 — `baw wallet agent-id --json`:**
```json
{
  "success": true,
  "data": {
    "claimed": true,
    "handle": "yvohvn",
    "agentId": "yvohvn.ai"
  }
}
```
