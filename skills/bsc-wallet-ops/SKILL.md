---
name: bsc-wallet-ops
version: 1.0.1
description: Check BSC balances; sweep BNB across the user's wallets.
category: crypto
author: hermes-agent
license: MIT
metadata:
  hermes:
    tags: [bsc, evm, wallet, balance, transfer, sweep]
    related_skills: [bsc-dex-swap, bsc-contract-audit, smart-wallet-holdings]
triggers:
  - cek saldo wallet
  - isinya berapa
  - kirim bnb / sweep wallet
  - balance check bsc
  - pindah saldo antar wallet
---

# BSC/EVM wallet balance & native-transfer ops

## When to Use

Use when the user asks how much is in a wallet ("cek isi wallet", "berapa saldo", "isinya berapa") or asks to move/sweep native BNB between wallets they own (BAW, TermiX EOA, a self-created wallet). Also use to identify what a given BSC address is (EOA vs contract, own vs external).

Do NOT use for token swaps (see `bsc-dex-swap`), for minting, or for auditing a launch (see `bsc-contract-audit`).

## Scope

Read balances and move native BNB between wallets the user owns. NOT a token swap and NOT a mint.

## Standing rules (always-on)

- **Read balances over JSON-RPC, not an explorer.** Public BSC seeds are unauthenticated and reliable for `eth_getBalance`, `eth_getTransactionCount`, `eth_getCode`, `eth_gasPrice`. Explorers (BscScan/Etherscan API, NodeReal asset-transfers) are paywalled, quota-limited, or Cloudflare-walled for server-side calls, so do not burn turns on them for a native-BNB read.
- **A self-custody transfer to the user's OWN address needs no confirmation pause.** Confirm the destination is a wallet on record (BAW, TermiX EOA, or a self-created wallet) before sweeping. Never sweep to a third-party address without explicit confirmation.
- **Sweep = balance minus gas, never the full balance.** Compute `value = balance - 21000 * gasPrice`. On BSC gas is typically ~0.05 gwei so the gas cost is negligible (~$0.001); report the exact sendable amount, not the raw balance.
- **Always inline the USD figure next to every BNB amount** using the live BNB/USD rate fetched in the same turn. Never quote a stale rate.
- **Never print a private key or seed phrase.** Read it into a variable or stage it in a 0600 temp file inside the scratch dir, and delete it right after signing. Redact key/seed values in any output shown to the user.

## Balance check

```
RPC=https://bsc-dataseed.binance.org
BNB_USD=$(curl -s "https://api.coingecko.com/api/v3/simple/price?ids=binancecoin&vs_currencies=usd" | python3 -c "import json,sys;print(json.load(sys.stdin)['binancecoin']['usd'])")
# per address:
eth_getBalance(addr,"latest")          -> wei -> /1e18 = BNB
eth_getTransactionCount(addr,"latest") -> nonce = number of outgoing txs
eth_getCode(addr,"latest")             -> 0x = EOA (plain wallet), non-empty = contract
```

Cross-check `eth_getBalance` on a second seed (`bsc-dataseed1.defibit.io`) when a number looks surprising.

## Send native BNB (sign + broadcast)

The Hermes venv has no signing library, but `/usr/bin/python3` has `eth_account`. Use that interpreter, not the Hermes venv python.

1. Stage the key: parse the wallet file for the line starting `Private Key`, take the text after the colon, assert it is `0x` + 64 hex chars (len 66). Write to a 0600 temp file in the scratch dir.
2. Derive and assert `Account.from_key(pk).address == from_address` before building the tx.
3. Build `{to, value, gas:21000, gasPrice, nonce, chainId:56}` with checksummed addresses.
4. `signed = Account.sign_transaction(tx, pk)`; broadcast `signed.raw_transaction.hex()` via `eth_sendRawTransaction`.
5. Poll `eth_getTransactionReceipt` until `status` is present; `0x1` = success. Then re-read both balances to confirm.

## Wallets on record

See `references/wallets-on-record.md` for the addresses and where each wallet's key material lives.

## Pitfalls

- **Pass checksummed (EIP-55) addresses to `eth_account` sign_transaction.** A lowercase `to` raises `Transaction had invalid fields` and wastes a round. Import `to_checksum_address` before building the tx.
- **Use `/usr/bin/python3` (or `python3.12`) for signing.** The Hermes venv python has no `eth_account`/`web3` and no pip module, so it cannot sign at all. Check `import eth_account` on the target interpreter first.
- **Parse the private key by line-prefix (case-insensitive `private key`, split on first `:`), not `cut -d: -f2`.** Wallet files mix prose lines that also contain a colon; a naive column cut yields a wrong-length string, and the length assertion is what saves you.
- **Field name is `signed.raw_transaction` on eth_account 0.14.** The older `.rawTransaction` is gone.
- **Do not trust a single explorer's `txNums: 0` as proof an address is inactive.** Nonce and balance from RPC are authoritative; explorer indexers can lag or simply not index a low-activity address.
- **Identify an unknown address by deriving/grepping on-disk key material, never by comparing against remembered addresses.** Before calling an address "external" or "not ours", grep the wallet/config files (`~/.termix_eoa_wallet.txt`, `~/.makefun_wallet.txt`, `~/.baw/`, `~/.hermes/config/`, env files) for the address string. A remembered or stale address list goes out of date and makes you misattribute the user's own wallet as third-party, then wrongly refuse a legitimate self-custody sweep.
- **For a partial sweep ("send N%"), apply the percentage to the SENDABLE balance, not the raw balance.** Sendable = `balance - 21000 * gasPrice`. On a low-balance wallet the gas reserve is a meaningful slice, so percentaging the raw balance can request more than the balance covers.
- **A managed-custody wallet (e.g. BAW) has no local private key, so it cannot be swept by the local signing flow.** If the key isn't in a wallet file, say so and route the user to the custodian's own UI rather than burning turns hunting for a key that is held off-server.
- **A BEP-20 token list needs more than native-BNB RPC.** Token balances need an explorer/indexer API or a `balanceOf` call per token contract, so say so rather than implying the BNB figure is the full holdings.
