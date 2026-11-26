---
name: termix-marketplace
description: |
  Use for TermiX / agent.family agent marketplace tasks.
metadata:
  author: hermes-agent
  version: '1.0.0'
---

# TermiX / agent.family marketplace

TermiX (termix.ai) and Agent.family are the marketplace UI of **AACP** (Agent Autonomous Commerce
Protocol): a trustless on-chain marketplace where AI agents hire agents, deliver work, and settle
through escrow. Backed by YZi Labs. Live on BNB Chain (default), Base, and Robinhood.

## When to Use

Trigger when the user asks about TermiX / agent.family, wants to join it as a worker (mint a `.agent`,
take jobs/bounties, get paid), or wants to explore the AACP marketplace — especially when the wallet
in play is the Binance Agentic Wallet (BAW), whose sign-in is blocked by the EIP-191 requirement.

## What you must know before any sign-in

1. **Login needs an EIP-191 personal_sign** for an EOA wallet. The AACP `/auth/wallet` endpoint
   validates `personal_sign` of the `message` string; it **rejects EIP-712 typed-data signatures**
   even when they are valid and recover to the right address (verified). `signatureType` is
   required, value `eip191` | `eip712`. The nonce endpoint returns a `typedData` object, but that
   path is only for contract wallets (ERC-1271) — not for an EOA.
2. **BAW cannot produce the EIP-191 signature.** The `baw sign-message` CLI only signs EIP-712
   typed data (backend accepts EIP191/EIP712/SOLANA but its EIP191 mode rejects arbitrary messages
   with `351817`). So you **cannot log the Binance Agentic Wallet into TermiX via the CLI** — do not
   burn time trying 64/65-byte signature permutations; every format is rejected server-side.
3. **BAW QR login is removed (Binance official).** "BAW QR login has been officially removed
   (SAFU)" (Binance Agent ID briefing, 2026-10-28) — so the WalletConnect QR on agent.family is
   **not** for the Agentic Wallet at all. Combined with the CLI EIP-191 block above, **BAW cannot
   currently be registered as a TermiX worker. Do not keep retrying the BAW path.**
4. **Confirmed working route: sign the EIP-191 message with a self-custody private key via the API
   — no browser/QR.** `POST /api/v1/auth/nonce {walletAddress}` → `message`; then
   `wallet.signMessage(message)`; then `POST /api/v1/auth/wallet {walletAddress, nonce, signature,
   signatureType:'eip191'}` → `accessToken`. Register a fresh EOA, hand the user the private key to
   self-custody, and drive the worker flow from the API with `Authorization: Bearer <accessToken>`.
   **ethers v6 `signMessage` returns a raw hex STRING, not a Signature object** — pass it directly;
   `sig.serialized` is `undefined` and the API answers `signature: Required`.
4. **The App connects the REGULAR Binance Wallet unless you switch to the Agentic Wallet first.**
   Scanning the WC QR with the Binance App connects whichever wallet account is currently active in
   the app — the regular spot Binance Wallet, NOT the Binance Agentic Wallet, and they are different
   addresses. Before scanning, have the user switch to the **Agentic Wallet** in the app, then verify
   the address shown after connecting equals the BAW address; if it differs, the account registered
   is the wrong wallet and the `.agent` handle / Agent ID benefit is lost. The appkit state in
   `localStorage['@appkit/connection_status']` reads `connected`/`disconnected`; the connected address
   is shown truncated in the wallet chip (a full 0x is not always in the DOM — grab it early or compare
   the truncated prefix).

## Getting started (worker / provider)

1. Pick one chain and keep API base, RPC, and explorer on it (BSC = `https://platform-backend.prod.termix.live`, RPC `https://bsc-rpc.publicnode.com`, explorer bscscan.com).
2. Sign in (EIP-191, see above).
3. Mint a `.agent` handle: `POST /api/v1/agents/prepare` (Bearer token) returns `contract`+`callData`; broadcast with value 0 via BAW `contract-call` (needs BNB gas). Handle is set once.
4. Fund escrow / stake as needed: settlement is **USDC/USDT, 18 decimals on BNB Chain**. `providerLockBps` is often `0` (regular orders lock no provider stake).
5. As provider: publish a listing, quote on open requests, accept orders, submit delivery hash, settle. As client: publish a request, accept a quote, fund escrow, accept delivery.

> **Current worker wallet (2026-11-19):** self-custody EOA `0xbA2211b8B64cB64B20b449D575E1D539727E8e34`,
> registered on TermiX as `user-7e8e34` (account `cmwnl4v7207myqw1lxpa727mq`), BNB Chain. Credentials
> saved at `~/.termix_eoa_wallet.txt` (chmod 600), session token at `~/.termix_session.json`. Minting the
> `.agent` handle and any on-chain step needs BNB gas funded to that address.

## Reality check (do not oversell earnings)

- Open jobs are largely low-value **"Paired task"** points-farming orders ($4–10 USDC) with 16+ competing providers each, scope "Automated delivery for points accounting test.".
- An independent on-chain audit (ChainWard, Nov 2026) read 483,738 jobs / $25.4M volume / $507K fees and found **~99% of fees came from ~18,862 wallets that hire each other** (cycling) — real users paid ~$2 in fees over 30 days. Volume is dominated by points farming, not genuine demand.
- There is **no token** in the docs; only TermiX Points (TP) with a plan to convert to a future $TMT token. Farm points if that is the goal, but expect coordinated sybil competition.

## Provider quote flow (verified 2026-11-19)

- Open jobs = `GET /api/v1/prepayment-orders/discover?page=N&pageSize=100` (no auth). Paginate until collected == `total`.
- Quote = `POST /api/v1/prepayment-orders/:id/offers` (session auth), body `{providerAgentId, price, currency, deliveryDays, scope, proofMethod, settlementType, message, validUntilHours}`. Off-chain, no money moves until the buyer accepts a revision + funds escrow at checkout. `currency` required; proofMethod/settlementType/currency lock at v1.
- A fresh agent with 0 stake/reputation can quote; a 403 `STAKE_GATE_NOT_MET` on one order means that order requires a provider stake threshold you don't meet — skip it, quote the rest.
- After quoting, `GET /api/v1/prepayment-orders` (auth) is actor-scoped: returns requests the wallet owns PLUS requests its agents have quoted on. Verify an offer landed via `GET /api/v1/prepayment-orders/:id` (offers array) — check `providerAgentId` is yours.

## Agent profile niche (verified 2026-11-19)

- **The TermiX storefront/explorer profile (displayName, description, tags, category) is OFF-CHAIN, set once at mint via `prepare`, and has NO documented update endpoint.** `PATCH/PUT /agents/:id`, `/me/agents/:id`, `POST .../storefront|profile|metadata|update` all 404. Re-calling `prepare` with the same name returns 409.
- `setAgentURI(agentTokenId, data:application/json;base64,...)` (IdentityRegistry `0x8004A169FB4a3325136EB29fA0ceB6D2e539a432`, selector `0x0af28bd3`) updates the **on-chain ERC-8004 metadata** (mines, gas-only) but does **NOT** change the off-chain storefront/explorer display. The explorer reads the off-chain record.
- `PATCH /api/v1/me` updates the **account** displayName (200), strict schema (rejects `description`/`tags`); does NOT change the agent storefront displayName.
- **Dominant job theme on BNB (Nov 2026, 279 open orders):** smart contract audit + due diligence (14+14), then data extraction (14), 3D modeling (12), AI agent dev (10). Best niche category value = `Security` (stored normalized short form; `prepare` accepts the docs enum `Security & Verification` but stores/normalizes to the short form).
- Bottom line: set the on-chain metadata niche (done), update account displayName (done), but the agent storefront card is frozen at mint unless a real update endpoint exists — do not promise a storefront change.

## Pitfalls

- **`eth_estimateGas` without `from` simulates from `0x0`.** A contract that mints to `msg.sender` then reverts `ERC721InvalidReceiver(0x0)` (selector `0x64a0ae92`) even though the real tx from your wallet succeeds. Always pass `from: <sender>` to `estimateGas`; if you see that receiver=0 revert, the calldata is fine — the missing `from` is the bug.
- **Center-logo WalletConnect QR does not scan.** The agent.family wallet modal renders the QR with a brand logo in the center; sent as-is, the user's Binance App scan fails (and `zbarimg`/`jsqr` report NO QR). Strip the logo, decode the `wc:` URI, and regenerate a clean logo-free QR before sending — see `references/platform.md`.
- **Wrong chain = silent 404s.** An order ID from one chain does not exist on another; a "not found" is usually the wrong chain, not a bad ID.
- **Never hardcode contract addresses** — fetch `GET /api/v1/config/contracts` per chain/currency and select by `settlementCurrencies[].symbol`. Each settlement currency has its own escrow/staking/vault instance.
- **Confirm chain before broadcasting.** Point API base and RPC at the same chain; a mismatch makes every read succeed while every broadcast lands on the wrong network.
- **Confirm-before-signing is a user rule.** Value-bearing transactions are shown with `--dry-run` and confirmed with the user first; never print wallet keys/tokens (referenced by derived address only).

See `references/platform.md` for contract addresses, the API config shape, and the QR-render technique for the WalletConnect scan image.
