# binance-agentic-wallet-archive

Archive of everything related to the **Binance Agentic Wallet (BAW)**, created 2026-11-27
when the user switched away from BAW to other work. Nothing here is live — it is a
frozen reference. To resume BAW work later, restore files from this repo.

## Contents

| Path | What it is | Source it was copied from |
|---|---|---|
| `skills/binance-agentic-wallet/` | Main BAW knowledge skill: 25KB `SKILL.md` + 18 `references/` docs (auth, send, swap, defi, orders, gas, approvals, x402, agent-id launches, free-mint hunter, security, etc.) + 1 script (`agent-id-exclusive-token-launches.mjs`) | `~/.agents/skills/binance-agentic-wallet` (was symlinked from `~/.hermes/skills/`) |
| `skills/sign-baw/` | BAW QR sign-in / re-auth workflow (`SKILL.md`) — session-expiry traps, `ALREADY_CONNECTED` shortcut, third-party QR legitimacy check | `~/.hermes/skills/sign-baw` (+ 8 identical copies across `~/.hermes-mkf*/skills/`) |
| `skills/bsc-wallet-ops-snapshot/` | Snapshot of the generic BSC wallet balance/transfer skill **at the moment BAW was removed** (contains the BAW address row). The live version still exists, minus BAW. | `~/.hermes/skills/bsc-wallet-ops` |
| `data/baw/session.json` | BAW session state (223 bytes) | `~/.baw/session.json` |
| `data/baw/rwa-tokens.json` | RWA token metadata cache (302KB) | `~/.baw/rwa-tokens.json` |
| `data/baw_cli_path.txt` | Location of the `baw` CLI binary | `which baw` → `/usr/bin/baw` |

## Key addresses (for reference)

- **BAW (Binance Agentic Wallet), BSC/EVM:** `0x1b8cdb9e482f64d016a9dd8cce82b8258681bb8b`
  - Solana: `ShWieykuxzGf5VSgPWFyR6siwoxRaCyt2nvzyxKvuzT`
  - Key custody: managed by Binance Agentic Wallet infra — **no local private key existed on this server.**
  - Final action before archiving: swept ~95% of BNB out to `0xa74048c1b70a3a6de807e543b2994c3d9c5910db`; balance left ≈0.000755 BNB (dust).
- **Still-active wallets (NOT archived, still in use):**
  - TermiX EOA (worker): `0xbA2211b8B64cB64B20b449D575E1D539727E8e34` — key at `~/.termix_eoa_wallet.txt`
  - make.fun Solana signing wallet: `27G3VePwgerKYS2KZz3qWMUzQv2kFakGHwqp7Ms8aLS4`

## What was deleted locally (and lives on only here)

- `~/.agents/skills/binance-agentic-wallet/` (+ its `~/.hermes/skills/` symlink)
- `~/.hermes/skills/sign-baw/` (+ 8 identical copies in `~/.hermes-mkf*/skills/sign-baw/`)
- `~/.baw/` (session.json, rwa-tokens.json)
- BAW row in live `bsc-wallet-ops/references/wallets-on-record.md`
- BAW address entry from active-profile memory

## What was intentionally kept (not BAW-specific)

- `~/.hermes/skills/bsc-wallet-ops/` — generic BSC balance/transfer ops, still used for TermiX & other wallets.
- `~/.hermes/scripts/wallet_tracker/` — smart-wallet tracking across many wallets, not BAW-coupled.
- `baw` CLI binary at `/usr/bin/baw` — left in place; harmless without BAW skill/session.