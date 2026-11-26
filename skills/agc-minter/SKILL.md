---
name: agc-minter
description: "Use when the user wants to mint, claim, or sell AGC on BNB."
metadata:
  author: "hermes"
  version: "1.0.0"
  license: MIT
---

# AGC (Agentic Coin) — mint / claim / sell workflow

## When to Use

- "Mint N AGC" / "mintFree" / mode A or B — verify Agent ID + quota, preview, confirm, execute.
- "Claim AGC" / "claimFree" — check position maturity (`time + 86400`) before claiming.
- "Sell AGC" / AGC to BNB — remember the 2% sell tax; set slippage above it.

AGC lives on BNB Smart Chain (chain 56). Only wallets holding a Binance `.ai` Agent ID can mint.
The mint contract is the ONLY place to send BNB for minting; a plain transfer to it reverts.

## Contracts (verified on BscScan)

- Mint contract: `0x6288DFe86f22B53eEB6886aE2D78941de7483743`
- AGC token: `0x63dea5aCdbE1F27c968907D08610A5f0A0284bA6`
- Agent ID registry (ERC721): `0x60B9262456dE011F7d15a54CdD8c48bAaa8B022F`
- PancakeSwap V2 pair (AGC/WBNB): `0xE56041CdDBB46DB01c67B7A62684F428a04Db8C6`
- AGC sell tax: `TAX_BPS=200`, `BPS=10000` → **2% on sell**

## Before any mint

1. **Agent ID required** — `balanceOf(wallet)` on the Agent ID registry must be > 0, else `mintFree` reverts `NoAgentId`.
2. **Daily quota (mode A)** — read `quota(wallet, shares)`; field `aLeft` is how many A shares remain today. Mode A quota is 5,5,4,3 on days 1–4 then 1/day (+1 per referral).
3. **Exact value** — `mintFree(shares, referrer)` requires `msg.value == shares * 0.002 ether` exactly or it reverts `WrongValue`. Pass referrer `0x0` for none.
4. **Open & unpaused** — `quota().open` must be true and `quota().paused` false, else mint reverts.

## Mint preview & verification

- A `mintFree` preview's `balanceChanges` show ONLY the -BNB outflow. The AGC reward is NOT in the sim — it mints at `claimFree` 24h later — so a clean preview with just -BNB (and empty `risks`) is success, not a missing-AGC failure.
- After execute, verify the tx receipt `status=1` AND that `freePositionCount` incremented with a new `(shares, agc)` entry matching what you paid (shares × 35,000 at stage 4).

## Claim (mode A refund + AGC)

- A position matures at `time + 86400` (24h). Before maturity `claimFree` silently skips it (no revert, no AGC).
- `claimFree(ids)` (or `claimFree([])` for the oldest batch) mints the AGC reward to you AND refunds the BNB (shares × 0.002) in the same tx.
- Reward per share = current epoch base (`BASE0 >> stage`); it **halves each stage**: stage 4 → 35,000 AGC/share, stage 5 → 17,500, stage 6 → 8,750. Read the live `aAgcPerShare` from `quota()` before planning a mint/claim, never assume 35,000.
- **Value check before minting.** Each mint ties up `shares × 0.002` BNB for 24h. Compare that against what the AGC reward is worth at the current price: if `shares × aAgcPerShare × price_agc < shares × 0.002 BNB (in USD)`, the reward is worth less than the BNB you stake — skip the mint (or use the mode-B path only if its per-share reward justifies it). At late stages (5+), price-AGC is small and reward halves every stage, so the mint usually fails this check.
- A `claimFree` that reverts with empty data but should succeed is likely a stale node sim — re-check on a reliable RPC (see below).
- **Verify the position index EXISTS before broadcasting.** `claimFree(ids)` on a `id >= n` (no such position) reverts `BadPosition`; NodeReal returns it as **stripped empty data** (`execution reverted: 0x`), NOT as a `BadPosition` payload. So an empty-data revert is a genuine out-of-range index, not just a stale node. An index that is claimed or immature is skipped (`continue`, no revert, no-op) instead. A user-specified index (e.g. `claimFree([2])`) may not exist — diagnose by `eth_call`-ing `claimFree([0])`, `[1]`, `[2]`… (NodeReal, gas `0x2dc6c0`): the valid index returns `0x`, the rest revert. `pending(wallet)` tells you the TOTAL free BNB+AGC but NOT which index holds it. If the requested index reverts, surface it, propose the valid one, and get explicit confirmation before executing a different index. See `references/claimfree-positions.md`.

## Sell (AGC → BNB)

- **Judge AGC's price from the `market-order quote` (or the Binance price feed), NEVER from the on-chain AGC/WBNB pair reserve (`0xE56041CdDBB46DB01c67B7A62684F428a04Db8C6`).** That pair is a stale/dead pool — its reserve-implied price can be ~1000x off the real market price (observed: pair implied 5.96e-6 BNB vs real 5.9e-9 BNB). A quote that looks "1000x too low" against the pair reserve is usually the CORRECT quote, not a broken one — the pair reserve is the unreliable number. Cross-check the user's own price source (they may quote the Binance price) before declaring a quote broken, and never tell the user "the quote is broken / you'll lose 99.9%" off a dead-pool reading alone.
- Because AGC charges a 2% sell tax, a `market-order swap` needs `--slippage` above 2% (≈5% in practice). 1% and 2% both fail with `The current slippage is not enough`; 3% fills (observed 2026-11: 175k AGC quote 0.000979 BNB → fill 0.000959 BNB on a 3% order, ~2% below quote).
- **The 2% tax is a CONTRACT sell tax, NOT a configurable swap fee.** When the user names a "swap fee" cap (e.g. "swap fee max 0.5%"), that is the Binance Web3 Wallet trading fee — separate from, and far smaller than, the AGC contract tax. A slippage cap below 2% is unachievable for AGC no matter what fee the user allows. If the user's slippage cap is below the tax, do NOT just run the swap: surface the conflict ("slippage 1% < 2% tax, will fail"), show the quote at a workable slippage, and get the user to pick one (3% is the floor that fills).
- The quote's `toCoinAmount`/`slippage` do NOT guarantee execution — the gap between quote and actual fill is dominated by the 2% tax (not 10% as once misread from a single outlier); treat `toCoinAmount` as optimistic by roughly the tax rate and size the order to what you can actually lose at that fill, not at the quote.
- Small-value sells can be net-negative after gas — say so before spending the user's gas.

## On-chain read helpers

Keccak selectors via `python3.12` + `Crypto.Hash.keccak` (NOT `hashlib.sha3_256` — that is FIPS SHA3).

- `freePositions(address,uint256,uint256)` returns `FreePosView[]` of `(time, shares, bnb, agc, claimed)` — 5 words per element, laid out **inline** (no per-element head offsets, because the struct is all static members): `[offset(0x20), length, elem0(5 words), elem1(5 words), ...]`, so element `i` starts at word `2 + i*5`. A head-offset-style walk misreads member data and yields garbage timestamps. The user's position list is keyed by the wallet address.
  **But it is NOT reliably callable:** on the deployed contract `freePositions` (and `freePositionsCount`/`positionCount`/`getFreePositionCount`) revert to `0x`/empty on both the public dataseed RPC and NodeReal, so it cannot be used to enumerate the user's positions. To answer "have I minted/claimed N shares" or "is there anything claimable", read `pending(address)` (0x = reverted, not four zeros) plus the AGC token `balanceOf(wallet)` and `quota(wallet, shares)` (`aUsed`/`aLeft`) instead — those three are sufficient and always callable. Reward = shares × (BASE0 >> stage) is recoverable from `quota().aAgcPerShare` at the time the position was created.
- Ready selectors (the preview `action` field echoes these — reuse, don't recompute): `mintFree(uint256,address)` = `0x0db5ae5a`, `claimFree(uint256[])` = `0x73fc9ccc`, `balanceOf(address)` = `0x70a08231`.
- `pending(address)` returns `(freeBnb, freeAgc, rewardVested, lpWithdrawable)` — the fastest "anything claimable?" check; read it before calling `claimFree`. A result of exactly `0x` means the call reverted (not four zeros) — treat as error, do not decode.
- `quota(address,uint256)` returns `QuotaInfo` (17 words) in this order: `refCount, aCap, aUsed, aLeft, bCap, bUsed, bLeft, stage, aAgcPerShare, bRewardPerShare, bMultiplier, reserveLeft, totalShares, sharesLeftInStage, sharesLeftTotal, open, paused`. Note `refCount` is the FIRST field — naive decoding that starts at `aCap` is off by one word.
- Prefer the NodeReal RPC (`https://bsc-mainnet.nodereal.io/v1/<key>` from `~/.hermes/config/nodereal.json`) for `eth_call`/`eth_estimateGas`; public dataseed nodes can return a stale/divergent simulation (`execution reverted`) for a call that succeeds elsewhere.

## Scheduling a claim job (one-shot, self-delete)

When the owner wants a claim at a future time ("claim in 3h35m"):

- **Schedule format.** `schedule: 'in 3h35m'` is REJECTED — the duration parser only accepts simple
  forms (`in 30m`, `in 2h`, `every 90m`). Use the absolute ISO form (`'2026-11-07T08:00:55Z'`)
  computed from `now`; prefer landing a few minutes AFTER the position matures (`time + 86400`).
- **Self-delete.** A one-shot job goes idle after firing, it does not remove itself. Create the job,
  read its `job_id`, then `cronjob_manage action=update` to inject that id into the prompt's last
  step: `cronjob_manage action=remove job_id=<id>` — the firing agent deletes itself.
- **Pre-authorized.** The owner's schedule request IS the explicit command; the firing agent may
  preview → execute back-to-back without re-asking (cron runs cannot ask questions anyway).
- The job prompt must gate on `pending(wallet)` first (skip if `freeBnb==0 and freeAgc==0` —
  already claimed), then `baw contract-call preview --binanceChainId 56 --from <wallet>
  --to 0x6288DFe86f22B53eEB6886aE2D78941de7483743 --value 0 --inputData 0x73fc9ccc... --json`
  (`claimFree([])`), and only execute when `requireConfirmation=false`.

## Claim → re-mint loop (refund funds the next mint)

The claim's BNB refund (`shares × 0.002`) can fund an immediate re-mint of the same size — net
0 BNB out, only gas. Order is load-bearing:

- **Mint before claim reverts `insufficient funds for gas * price + value`** when the wallet's
  standing balance is below the mint value (e.g. 0.0005 BNB vs a 0.01 BNB mint). That revert is
  EXPECTED, not a bug — the refund must land first. Do the sequence claim → check balance ≥ value
  → mint.
- In the job prompt, gate the mint on the wallet's live BNB balance AFTER the claim receipt, and
  if it is still below value, report and stop rather than broadcast a doomed mint.
- 0.01 BNB = 5 shares (5 × 0.002). It passes the daily quota only when `quota().aLeft >= 5` —
  `aLeft = _aBase(age) + refCount`; on day 3 (age 2) the base is 4, so 5 shares needs `refCount >= 1`.
  Read `aLeft` from `quota(wallet, shares)` before scheduling a re-mint.

## Rules

- Read-only + claim/sell only at the user's explicit instruction; never invent a mint or claim the user did not ask for.
- Never send BNB to the AGC token contract — it is not refunded and is lost.
- The user mints only gas-only when automating; for AGC, mint/claim is only ever done on explicit user command.
