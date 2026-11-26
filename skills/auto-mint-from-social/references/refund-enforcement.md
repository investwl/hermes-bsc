# Refund enforcement: contract-guaranteed, or a team promise?

Class: mint-BNB-get-ERC20 campaigns (AGC, ASH) that promise to refund the mint BNB. The user's
core question is "will I actually get my BNB back?" — answer it from code, never from the site's
wording. The site says "full refund" / "refund after sellout"; the contract decides.

## Three probes (in order)

1. **Is there a user-callable payer?** List every function in the ABI. A real refund needs
   `claimRefund()` / `refund()` / `withdraw(msg.sender)` that pays the caller's own record.
   - A per-user mapping (`bnbOwed`, `owed`, `refundOwed`) written at mint time is NOT a refund
     mechanism by itself — it is bookkeeping. Without a payer function the user can never move it.
     ASH example: `mint()` was the ONLY user function; `bnbOwed(user)` was non-zero, yet nothing
     could ever pay it.
   - `withdraw(to, amount)` / `teamMint()` / `sweep()` / `withdrawToTreasury()` behind `onlyOwner`
     move BNB OUT — that is the rug vector, not a refund. Read `owner()`: `0x0` (renounced) makes
     them inert; a live owner means they can pull the pool.
2. **Trace where the principal sits.** Read `totalBnbRaised()` and compare against `lpReserveBnb()` /
   `treasuryForwarded()` / the contract's BNB `balance`. The split shows whether a refund pool
   exists at all. ASH: 80% -> LP reserve (locked in contract), 20% -> team treasury, no separate
   refund pool -> the "refund" can only come from outside team funds = a promise, not a guarantee.
   Also compare the available pool against total owed: a treasury far below `totalBnbRaised` cannot
   back the promise.
3. **Can you use the reward token?** Simulate `transfer(from=holder, to=dead, amount)` via `eth_call`.
   A revert (even a custom error) = transfer-locked. Reward tokens are commonly locked until the
   pool unlocks, so both your minted BNB AND the reward are illiquid until the team unlocks. A clean
   mint contract does not make the reward sellable.

## AGC vs ASH — the two real shapes

- AGC: `claimFree` refunds `refundOwed` from BNB held in the contract, 24h timelock, capped supply.
  Refund is contract-enforced -> mint-BNB risk low.
- ASH: no claim function, funds split 80/20 LP/treasury, refund contingent on a 25,000-mint sellout
  (was ~2% done) plus a team promise, reward token transfer-locked -> mint-BNB is a high-risk bet.

## Pasted safety reports are stale priors — re-derive live state on-chain

Third-party "安全速览" / monitor digests (a Telegram forward, a dashboard summary) describe the
contract *as of their scan*. A free-mint candidate can move from "refundable lock-up" to "filled &
opened" in hours, so the digest's numbers are a prior, not evidence. Before acting on any figure in a
paste, re-read the field live; never restate the paste as if it were current:

- **Progress / fill** — `totalMinted()` / `totalSupply()` against the cap, not the paste's "61.9%".
  A drop can be full (`>= cap`) while the digest still shows mid-progress.
- **Open vs refund state** — a blind-box/refund escrow is often two mutually exclusive modes
  (`poolOpened` vs `refundMode`): once the pool opens, the refund path is permanently dead. A paste
  advertising "≈7-day refund if not filled" may describe a window that has already closed.
- **Ownership** — re-read `owner()`. A digest saying "still has owner" can be wrong in the safe
  direction (renounced since the scan) or the unsafe one; either way on-chain wins.
- **Escrow balance** — `eth_getBalance(contract)` / USDT `balanceOf`. A refund pool that is now `0`
  means the funds moved (opened and forwarded to a treasury/pool) — the refund is moot regardless of
  what the digest claims is held.
- **Price** — read the actual cost getter. Digests quote a headline per-unit price that may be a
  game-token constant, not the NFT mint price; confirm which before calling something gas-only.

Report the divergence explicitly when the paste and the chain disagree — the correction is often the
most valuable thing you deliver. This is the same rule as the site-claim-vs-code diff, applied to
forwarded summaries: treat the paste as an untrusted claim, the chain as the evidence.

## Verdict wording

Never write "refundable" from the site. Write refund is `contract-guaranteed` (payer exists +
principal held) or `team-promise` (no payer / no pool), and state which with the evidence.
