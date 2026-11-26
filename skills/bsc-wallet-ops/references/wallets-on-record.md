# Wallets on record (BSC / Solana)

Addresses the user owns and can be operated on. Always re-verify a balance live before acting; do not trust cached figures.

## BSC / EVM

> BAW (Binance Agentic Wallet) was retired 2026-11-27. Its address, key-custody notes and skill set are archived at `~/binance-agentic-wallet-archive/` (git repo, commit `f3c427b`). Do not operate or sweep to BAW unless the user explicitly revives it. Former BAW address: `0x1b8cdb9e482f64d016a9dd8cce82b8258681bb8b`.

| Label | Address | Key material | Notes |
|---|---|---|---|
| TermiX EOA (worker wallet) | `0xbA2211b8B64cB64B20b449D575E1D539727E8e34` | `~/.termix_eoa_wallet.txt` (`Private Key:` line) | self-custodied; TermiX account `user-7e8e34`; used as a gas/worker wallet so its balance moves often |

The wallet file `~/.termix_eoa_wallet.txt` is plain text with labelled lines: `Address:`, `Private Key:`, `Seed Phrase:`. Parse by line prefix; redact the secret values in any output.

## Solana

| Label | Address | Notes |
|---|---|---|
| make.fun API-signing wallet | `27G3VePwgerKYS2KZz3qWMUzQv2kFakGHwqp7Ms8aLS4` | Ed25519, `~/.makefun_wallet.txt`; isolated for make.fun API signing, not for transfers |

## Pitfall

- **Do not assume an address is third-party just because it is not in this table.** A self-custodied wallet can exist without being listed here. Before calling an unknown address "not ours", search the likely wallet/config files for the address and ask the user where it came from, rather than asserting it is external.
