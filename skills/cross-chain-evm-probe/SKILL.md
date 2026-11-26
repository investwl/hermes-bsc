---
name: cross-chain-evm-probe
description: "Probe non-BSC EVM tokens: RPC, proxy, ERC-20, holders."
metadata:
  author: hermes
  version: "1.0.0"
  license: MIT
  hermes:
    tags: [audit, evm, cross-chain, rpc, proxy]
    related_skills: [bsc-contract-audit, smart-wallet-holdings]
  whenToUse: A token/NFT contract is named on a non-BSC EVM chain and the user wants it probed on-chain (verification, privileges, proxy, holder participation) — no BSC-normed score, factual evidence only.
---

# Cross-Chain EVM Contract Probing

## When to Use

A promo card, forward, or the user names a token/NFT contract on a non-BSC EVM chain ("Elysium",
"HyperEVM", "Montra", pair with HYPE, Base, Arbitrum) and wants it probed on-chain before deciding —
verification, privilege inventory, proxy resolution, or whether tracked smart wallets hold it. Use
this for the factual on-chain layer; use `bsc-contract-audit` for a full BSC /100 scored verdict.

The `bsc-contract-audit` rubric is BSC-normed (chain 56: fees, liquidity, pairs) and its scope says
non-BSC = claim-based review. But a token on another EVM chain CAN still be probed on-chain for
factual evidence — verification, privilege inventory, proxy resolution, plain-ERC-20 classification,
and tracked-wallet participation. The blocker is never the chain; it is finding the right RPC and
chainId. This skill carries that probing layer. It does NOT emit a BSC /100 score.

## Procedure

1. **Confirm the chain, not the card.** Probe `eth_chainId` on a candidate RPC and match it to the
   explorer you will cite. A wrong-chain RPC silently returns empty `eth_getCode` (`0x`) for a live
   token — which reads as "contract doesn't exist" when it is just the wrong network.
2. **Resolve the chain's RPC.** Chain name reuse is the trap. Elysium is the live example:
   - OLD Elysium mainnet: chainId **1339**, RPC `https://rpc.elysiumchain.tech` (Vulcan Forged).
   - NEW Elysium mainnet (Kinetiq, launched 2026-11-09): chainId **99901**, public RPC
     `https://rpc.elysium.kinetiq.xyz`, native gas **HYPE**, an Arbitrum Orbit L2 settling to
     HyperEVM (chain 999). `elyscan.live` is the NEW-mainnet explorer. A token that pairs with HYPE
     and is called "Elysium" is 99901, not 1339 — it has empty code on the 1339 RPCs.
3. **Verify + classify.** Sourcify (`/server/v2/contract/<chainid>/<addr>?fields=all`), then probe
   the risky getters. All of `owner()`, `paused()`, `fee()`, `buyFee()`, `sellFee()`, `maxTxAmount()`,
   `maxWalletSize()`, `tradingEnabled()`, `pair()`, `deadAddress()` reverting together = a plain
   no-owner, no-fee, no-pause, no-cap ERC-20. Confirm no fee by simulating a `transfer` and checking
   the recipient's delta equals the amount. A revert on a getter means "function does not exist",
   not "gated".
4. **Resolve the proxy before concluding anything.** A contract whose `eth_getCode` is ~46 bytes is
   almost always an EIP-1167 minimal proxy: `0x363d3d373d3d3d363d73 <20-byte impl> 5af43d82803e903d91602b57fd5bf3`.
   Extract the implementation from bytes 10–30 (`impl = '0x' + c[20:60]` — hex chars 20-60, right after the 10-byte `363d…363d73` prefix; a one-byte-shifted slice like `c[22:62]` returns a wrong address). **EIP-1167 proxies are NOT
   upgradeable** — the implementation is baked into the bytecode, no admin, no `upgradeTo`, no EIP-1967
   slot. Audit the implementation as permanent logic. (Contrast: an EIP-1967 proxy can be upgraded and has a live
   `0x3608…` slot, but `0x000…0` at the STANDARD slot `0x360894a13ba1a3210667c828492db98dca3e2076cc3735a920a3d5051c18fac6`
   does NOT mean the implementation is absent — some proxies hard-code a DIFFERENT 1967 slot literal
   (e.g. `…ca505d382bbc`) and delegate fine while the standard slot reads `0x0`. Tells: `eth_getCode`
   ≈ 134 bytes (proxy-sized) with view calls succeeding (`totalMinted()`/`token()` work) while the
   standard slot is `0x0` = custom-slot proxy, not a non-proxy. Extract the REAL slot from the proxy
   bytecode's PUSH32 (a `63`-prefixed 32-byte literal starting `360894a1…`) and read THAT. Related
   trap: a Sourcify `runtimeMatch: match` (not `exact_match`) that returns a proxy-template ABI
   (constructor + `Upgraded` event only, ~7 entries) is a FUZZY FALSE match — do not conclude it is
   an ERC1967Proxy from the match; resolve the implementation from the bytecode slot.) Probe
   through the proxy address for `name`/`totalSupply`/`balanceOf` (delegation), but resolve and audit
   the implementation for the privilege inventory. When the implementation is UNVERIFIED (no Sourcify
   source), inventory its functions by scanning the runtime bytecode for PUSH4 selectors
   (`re.finditer(r'63([0-9a-fA-F]{8})', code[2:])`) and mapping them to known sigs — e.g. `40c10f19`/
   `a0712d68` = `mint(address,uint256)`, `8da5cb5b` = `owner()`, `f2fde38b` = `transferOwnership`,
   `6a761202` = `rescueToken`. A set containing only name/symbol/transfer/owner/transferOwnership and
   NO mint selector is a fixed-supply non-mintable token even if the source is unavailable.
5. **Scan tracked wallets without tripping the RPC.** A free public RPC has no SLA and throttles
   under concurrent load (12 workers → ~352/849 `balanceOf` calls failed on one pass). Patterns that
   work: lower concurrency (6–8) + per-call retry with backoff, then a patient serial second pass
   (≈1.5s spacing) over the failures until every wallet resolves; or read the explorer's holder list
   (one fetch) and intersect with the tracked set instead of thousands of `eth_call`s. A `/holders`
   path may 404 (client-rendered) — read the main token page's holder table. **Never conclude 0
   holders from a scan where a large share of calls errored** — report it as "N/849 failed,
   inconclusive" rather than a false "no smart wallets".

## Pitfalls

- A guessed selector reverts and reads as a dead function. Compute it (`from Crypto.Hash import keccak`)
  or use the audit skill's `rpc.py selector()`. Never `hashlib.sha3_256` — that is SHA3, not Keccak-256.
- An empty `eth_getCode` on the RPC you happened to pick is not proof the token doesn't exist —
  confirm the chainId matches the explorer first.
- A card's chain label is advertising; trust `eth_chainId` + the explorer's own network label over it.
- Non-BSC fees/liquidity norms do not transfer — report factual evidence, not a BSC-style verdict.
- **A struct/multi-word ABI return decoded as one `int` is garbage, not a value.** A getter that
  returns a struct (e.g. `status(address)` returning 17 words: free-left, counter, ids, booleans)
  produces a 1088-char hex string; `int(result, 16)` over the WHOLE thing gives a meaningless huge
  number that looks like a live value. Decode word-by-word: split `result[2:]` into 64-char chunks
  and read `word[0]` as the free/state field, `word[1]` as the counter, etc. The contract's ABI
  order, not the first 32 bytes, defines the layout — a single-word getter is the only case where
  `int(result,16)` is safe.
- **Bash has no Python slicing — never write `"${VAR}"[2:]` or `${ADDR}[2:]` in a shell-built calldata
  string.** Bash parses `[2:]` as a shell expansion/word, not string slicing, and the resulting JSON
  body is malformed → the RPC answers `code -32700 Parse error` (or silently wrong calldata that
  `eth_call` reverts on). Build calldata/topics in Python (`addr[2:].rjust(64,'0')`), or in bash use
  `"${ADDR:2}"` (Bash parameter expansion) — never the Python bracket form.
- **A metered/premium RPC (NodeReal key) dies with `code -32005` / HTTP 429 when its monthly quota is
  exhausted, and the error does not say which call failed.** That is environment state (top up or
  rotate the key), not a contract finding. Order reads: use a free public node
  (`bsc-rpc.publicnode.com` etc.) for plain `eth_call`/`eth_getCode` probes; reserve the metered RPC
  only for the archive `eth_getLogs` reconstruction free nodes cannot serve. A cron script hardcoded
  to the metered RPC fails at the same minute every day once quota runs out.

## Evidence rules

Trust order: on-chain `eth_call`/`eth_getStorageAt` at a pinned block > verified source (Sourcify) >
simulation > explorer. Every factual claim carries the command + block that produced it. Never
judge by name/art/follower count. Keep "absent" separate from "unknown".
