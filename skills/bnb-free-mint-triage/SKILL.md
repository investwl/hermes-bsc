---
name: bnb-free-mint-triage
description: Check if a BSC mint still has a live free gas-only slot.
metadata:
  version: "1.0.0"
  license: MIT
  author: hermes
  hermes:
    tags: [bsc, nft-mint, free-mint, gas-only, agent-id, provenance]
    related_skills: [bsc-contract-audit, auto-mint-from-social]
---

# BNB free-mint eligibility triage

## When to use

Load when the user asks to **deep-dive a BSC mint candidate**, **check free-mint eligibility**,
**find who minted / who deployed a mint**, or **triage a list of free-mint opportunities** from a
launch monitor, and wants a gas-only verdict plus a provenance read. It answers "is a FREE mint
still open right now, and where did it come from"; load `bsc-contract-audit` for the full safety
scorecard (owner powers, honeypot, LP, sell path, 100-point verdict).

Goal: for one or more BSC (chain 56) mint contracts, answer three things with evidence — (1) is a
FREE gas-only mint still open for the wallet, (2) who deployed it and who has been minting, (3)
what does it cost in USD. Read-only throughout; never sign or mint without explicit user command.

This complements the safety rubric in `bsc-contract-audit`: that skill judges "is this contract
safe"; this one judges "is there a free mint still open RIGHT NOW, and where did it come from."
Load `bsc-contract-audit` for the full owner-power / honeypot / LP / 100-point scorecard.

For a proof-of-work–gated mint (`mint(nonce)` needing `keccak256(addr||nonce)` top-bits zero),
see [references/pow-mint-solver.md](references/pow-mint-solver.md) for the solver, the ABI
encoding pitfall, and the difficulty-phase coordination.

For the recurring byte-identical Agent-ID NFT launch template (Lumigeisha / Elybirds / Fangcount /
Zapcourier family — registry `0x60B9262456dE011F7d15a54CdD8c48bAaa8B022F`, `freeFor`/`quote`/
`freeClaimed`/`FREE_SUPPLY`/`mintedBy` getters, `Launched` event, on-chain art), see
[references/agent-nft-launch-template.md](references/agent-nft-launch-template.md) for the
fingerprint, the exact `freeFor` free-lane formula (min of per-wallet AND global pool), and the
decisive probe set — the fastest way to answer "is a free slot still left" for this family.

## Discovering candidates from the local catalog

When the user asks to "find BSC projects themed like X" (mining, delve/dungeon, game, …), the
fastest source is NOT X search (public X search needs auth; `r.jina.ai` cannot render search
results, only profiles/tweets) — it is the already-collected catalog:

```bash
python3 - <<'PY'
import json, re
KW = re.compile(r'mining|delve|delver|dungeon|excavat|mine bnb|挖矿|矿|地下城|探险|冒险|energy', re.I)
d = json.load(open('/home/ubuntu/.hermes/config/agentidhub_projects.json'))
for p in d.get('projects', []):
    blob = p.get('name','') + ' ' + (p.get('summary_zh') or '') + ' ' + ((p.get('verdict') or {}).get('ourTake_zh') or '')
    if KW.search(blob):
        addrs = [c.get('address') for c in p.get('contracts', [])]
        print(p.get('name'), addrs, (p.get('verdict') or {}).get('phase'), (p.get('verdict') or {}).get('risk'))
PY
```

`agentidhub_projects.json` holds ~1,000 BSC projects with `name`, `contracts[].address`,
`summary_zh` (mechanics + price), and `verdict.{phase,risk}`. **The catalog has no site/X field** —
after filtering, find each candidate's site/X via `web_search` on the name, and re-verify the
contract address on-chain (catalog addresses can be stale or point at a different deploy — see the
address-mismatch pitfall). `freeMinted()==freeCap` / `totalMinted==totalSupply` on the live
contract is what actually kills a "free" lane, not the catalog's `phase`.

## Procedure

1. **Verify the source first.** Sourcify `exact_match` only (a `match` or `SimilarMatch` means the
   ABI you read may not be the deployed bytecode):

   ```bash
   curl -s "https://sourcify.dev/server/v2/contract/56/$ADDR_LC" \
     | jq -r '{match,creation:.creationMatch,runtime:.runtimeMatch}'
   ```

   Unverified ⇒ the free-mint logic cannot be trusted; say so and lower confidence.

2. **Read the project's own agent skill file before guessing any selector.** Agent-ID-gated
   mints routinely publish a `<site>/<project>-skill.md` (linked from the site's mint prompt)
   documenting the EXACT selectors and the free-lane step-by-step (`mintOpen`, `freeUsed`,
   `questionFor`, `mintFree`, `totalMinted`, `mintedBy`, `ownerOf`, `PRICE`). This is the
   fastest, most authoritative interface source — faster and safer than guessing selectors or
   scanning an unverified ABI. Fetch it with `web_extract`, then cross-check every selector it
   gives against on-chain `eth_call` (correct values / no revert) to confirm the documented
   design is the deployed one. A skill file whose selectors all match the live contract is
   strong coherence evidence even when Sourcify is unverified.

3. **Pull the ABI and read the verified `_quote` / mint body.** The free-mint flag is an AND of
   several live conditions. Read them from source, not from a guessed return value:

   ```bash
   curl -s "https://sourcify.dev/server/v2/contract/56/$ADDR_LC?fields=abi" | jq -r '.abi'
   # source CONTENT for reading the mint body / PoW gate / onlyOwner set (same endpoint):
   curl -s "https://sourcify.dev/server/v2/contract/56/$ADDR_LC?fields=sources" \
     | jq -r '.sources | to_entries[0].value.content' > /tmp/<name>.sol
   ```

   Then probe each gate with `eth_call` (see *The three live gates*).

4. **Decode `quote()` correctly.** It usually returns a struct whose first word is `quantity`, not
   `freeQuantity` — see the pitfall below before declaring a wallet "has a free slot".

5. **Simulate the mint at `value == 0`** with a FUTURE deadline and `maxCost >= quote.cost`.
   A revert names the closed gate; read the reason.

6. **Establish provenance** — deployer and recent minters — using the archive-gated recipe below.
   Recent-mint activity tells you whether the mint is live or dead.

7. **Report.** Every BNB amount gets its USD conversion inline (see *Reporting convention*).

## The three live gates (re-read at decision time)

Free-mint eligibility is DYNAMIC STATE. A launch monitor's `gas_only` flag or a site's "first mint
free" banner can be stale. All three must hold:

1. **Global free quota not exhausted** — `freeClaimed() / freeMintedShares()` below
   `freeCap() / maxFreeClaims() / FREE_CAP()`. `counter == cap` ⇒ free tier DONE.
   Counter names vary (`freeQuota`/`totalMinted`/`remainingFree()` vs `freeClaimed`/`freeCap`), so the
   decisive probe is `costOf(wallet,1)` (or `quote(wallet,1).cost`): `0` = still free, `>0` = the free
   window is gone even for an Agent-ID holder. A listing's "free remaining N" is a stale snapshot —
   on-chain `totalMinted` can already exceed `freeQuota` while the listing still advertises slots.
   A `mint(1)` value-0 revert with reason `"exact payment required"` (`Error(string)`, selector
   0x08c379a0) is the contract confirming cost > 0 — the free phase is over even while the site says
   "first mint free" (Fortune Paws: `totalMinted` 354 ≥ `freeQuota` 333).
2. **Token not yet opened** (share / mint-then-open designs) — `token.openAt() == 0`. Once
   `openAt != 0` and `tradingOpen() == 1`, the free window has closed and the same `mint()`
   becomes paid. Check the TOKEN contract, not just the mint contract.
3. **This wallet has not claimed** — `quote(wallet,1).freeQuantity >= 1`, and
   `walletMinted(wallet) == 0` / `balanceOf(wallet) == 0`.

## Executing the free mint — preview hard-gate

Triage answers "is it open"; execution is a separate, gated step. Run every mint
through Binance Agentic Wallet preview and treat the simulation as a veto:

```bash
baw contract-call preview --binanceChainId 56 --from <wallet> \
  --to <contract> --value 0 --inputData <selector+args> --json
```

ABORT (do not execute; tell the user why) if ANY of these is non-empty in
`data.simulationResult` / `data.risks`: `allowanceChanges` (token approval
requested), `authorityChanges` (operator/permit grant), `riskDetails` (any
flagged risk), or if `value != 0`. Clean gas-only = `simulationCode ==
"000000000"` AND all three lists empty. Execute only after an explicit per-tx
"yes", reusing the `requestId` returned by that same preview.

- **Never add an approve to make a mint succeed.** If the contract needs an
  allowance, the mint is not gas-only — abort. Do not build an "auto-approve"
  path even when asked: the correct response to a contract that wants approval
  is to refuse, not to grant it.
- **Preview expires.** `data.expiresAt` (ms epoch) is short; execute promptly or
  re-preview — a stale `requestId` fails.
- **A signature in the calldata is not "no signature".** A 65-byte (`0x41`
  length prefix) bytes blob in `inputData` is an ECDSA signature: the sim can
  still be value-0 / no-approval, but the calldata is bound to that signer.
  Flag it and require confirmation; never present a signed-calldata call as a
  gas-only no-signature mint.

## Pitfalls

- **Mislabeling the `quote()` struct.** The first two words are usually `quantity` then
  `freeQuantity`. Calling word[0] "free" makes a wallet with zero free allocation look claimable.
  Decode by the declared field order from verified source, and cross-check: a `freeQuantity >= 1`
  while `freeClaimed == freeCap` is a contradiction — you decoded the wrong word.
- **Every tuple field is its own 32-byte ABI word — never pack `uint32`/`uint8` fields.** A
  `config()`-style struct return pads each member to its own word; hand-decoding 4×`uint32` as ONE
  packed word (or reading a `uint8` from the wrong word) yields nonsense (`eggCap=0,
  eggBaseBits=1000` when the real values are `1000` and `34`). Decode per-word in declared order, or
  pull the ABI (`?fields=abi`) and confirm the layout before trusting any number.
- **A Next.js/SPA page's numbers can be pre-hydration placeholders — read state on-chain.**
  `web_extract` on `stonkit.fun` returned "创世已铸造 0 / 8,000" and "解题 Mint 0 / 1,000" while the
  verified contract was already FULL (8000/8000 genesis, 1000/1000 egg, `phase=PHASE_OPEN`, pool
  live with reserves). SSR/static HTML ships placeholder zeros before client JS fetches real state.
  Never take a page's mint/supply counts as the truth: read `genesisCount`/`eggShares`/`phase`
  on-chain, and the on-chain value wins over any rendered number.
- **`deadline == 0` in the sim.** Deadline-shaped mints
  (`mint(qty, maxCost, minOut, deadline)`) revert `Expired` when you pass `0`. Pass
  `now + 3600`; the `Expired` you get otherwise is your bug, not the sale ending.
- **Trusting a stale `gas_only` label.** A monitor flag is a snapshot. Re-read gates 1–3 on-chain
  before telling the user a free mint is available. Also read `mintPrice()`/`cost()`/`PRICE()`
  on-chain: a feed that says `gas_only, price 0` can sit over a contract with a real paid path
  (Lycanthrax 0.00005 BNB, AgentCoffee 0.02 BNB from bia_feed.json) — the gas-only waiver then
  covers only the free branch, and the coexisting paid path must be reported as a note, never
  re-applied the waiver.
- **An untyped getter call reads as `0x000…0` on a live open mint.** `rpc.py call $ADDR "mintOpen()"` (no return type) returns the raw undecoded 32-byte word — a real `true`/open mint prints `0x000…0`, which reads as "closed / gated" and can kill a legitimate fast-mint. Always pass the full return type in the call string: `"mintOpen()(bool)"`, `"FREE_SUPPLY()(uint256)"`, `"quote(address,uint256)(uint256)"`, `"freeLeft(address)(uint256)"`. A getter that returns 0 with no return-type annotation is UNPROVEN, not zero — re-call it typed before drawing any gate conclusion (seen this session: one untyped read returned zeros for `mintOpen`, `FREE_SUPPLY`, `MAX_SUPPLY`, `PRICE`, `freeClaimed` on a live mint that was open with 4,251 free slots).
- **A custom-error revert on `mint(1)` value 0 is NOT proof the mint is closed or not-open.**
  When the free counters are positive (`FREE_PER_WALLET=1`, `freeLeft>=1`, `quote(wallet,1)==0`)
  but `mint(1)` at value 0 reverts with a custom-error selector (not bare `0x`), the usual cause is
  an **Agent-ID / `msg.sender` gate simulating from the wrong `from`** — a default `0x000…0` (or
  node-default) `from` holds no Agent ID, so `require(agentIdOf(msg.sender) != 0)` reverts
  `NoAgentId()` and reads as "closed". Re-simulate with `from` = the real wallet (`eth_call`
  `{from: <wallet>, to: <mint>, data: <calldata>, value: 0, gas: 300000}`) and re-probe
  `freeLeft(wallet)`/`quote(wallet,1)` with the USER as the address arg. If it passes with
  `from`=user, the mint is **OPEN and Agent-ID gated** — mint it (per the user's gas-only auto-mint
  rule), do not report "not yet open". Only after `from`=user still reverts is the sale genuinely
  not-open / a different gate; then read the sale-active getter and re-check when it flips.
- **Three different Agent-ID gate flavors.** An agent gate is either `balanceOf(wallet) > 0` (holds any
  Agent ID NFT), `handleOf(wallet)` returning a non-empty `.ai` name (holds a READABLE handle —
  Marsgent uses `AGENT_ID.handleOf(msg.sender)` and reverts `NoAgentId` when the handle is empty), or
  an **arithmetic-question gate**: `questionFor(wallet)` returns three uint256 words `(a, b, op)`
  with `op` 0=add, 1=sub, 2=mul; you compute the answer and pass it to `mintFree(answer)` (Orivia:
  `a=68, b=58, op=1` → `answer 10`). A wallet holding an ID NFT but no readable handle passes the
  first and fails the second. Read the gate from verified source (or the project skill file) before
  judging, and probe BOTH `handleOf(wallet)` and `balanceOf(wallet)` on the registry to know which
  flavor it is. **Confirm a question gate is real by simulating a WRONG answer**: correct answer
  succeeds at value 0 while a wrong answer reverts a `WrongAnswer` custom error — that pair proves
  the gate is live, not a dead selector.
- **The revert reason lives in JSON-RPC `error.data`, not `result`.** A reverting `eth_call`
  returns `result: null` plus an `error` object; `d.get("result")` silently yields `None` and you
  lose the reason. Capture `error.data`: `0x08c379a0` = `Error(string)`, a bare 4-byte selector = a
  parameterless `CustomError()`. When source is not fetchable, decode the selector by brute-forcing
  `keccak256("<Name>()")[0:4]` over candidate names (`NoAgentId`, `SaleNotActive`, `WrongValue`,
  `AlreadyMinted`, …) — this session matched `0xf947691f` to `NoAgentId()` that way.
- **If selector brute-force fails, read the counter instead.** When a value-0 mint/claim reverts a
  selector that matches no candidate name (OUPE `claimFree` `0x0d9ab13f` — a dead end), the fastest
  authoritative answer is the free counter: `freeClaimed()` vs `FREE_MAX()` (or `remainingFree()` /
  `totalMinted()` vs `freeQuota()`). `counter == cap` means the pool is empty regardless of which
  undecodable error fired; stop decoding and report the quota state.
- **The listing's address can differ from the site's live contract.** Same project name, different
  address: OUPE listing pointed at `0x7cd1…` (777 free, `opened=0`) while oube.fun's own prompt
  boxed the live `0xeFe2adD…` (444 free, `opened=5`). Never attach a site or audit verdict to the
  listed  address without reading the address the official site itself exposes (often in its
  connect/mint prompt); a mismatch means the listing is a stale or wrong deploy — audit the site's
  address.
- **A shared website-builder slug can serve a DIFFERENT project.** A minting-page link on a
  multi-project host (hark.site, pages.dev, etc.) is not project-scoped: the same
  `hark.site/s/<uuid>` slug that once served "Agent Miner" later rendered "Eagle Mint"
  (different contract). Before attaching a site to a contract, fetch the URL and confirm the
  project/contract it actually shows matches the address being audited — a link can rot to
  another project without any change on your side. Treat a builder-hosted link as unverified
  until the rendered page names the audited contract.
- **A NodeReal key at monthly-quota-exhausted is DEAD, not transient.** It returns
  `-32005 / reached your monthly quota limit`; replace it with a fresh key from a new NodeReal
  account, then `grep -rl <old-key> --include=*.py --include=*.sh --include=*.json` and replace it
  in EVERY file (it is hardcoded across tracker + audit + monitor scripts, not just
  `~/.hermes/config/nodereal.json`). Burst `429` (not quota) is different: add backoff + retry.
  `bsc-rpc.publicnode.com` is a free substitute for plain `eth_call`/`eth_blockNumber`, but
  `nr_getAssetTransfers` is NodeReal-only — no public RPC has it.
- **`rpc.py call` cannot ABI-encode a `bool` argument.** Passing `false`/`true` to a signature
  like `mint(uint256,bool)` raises `ValueError: invalid literal for int() with base 0: 'false'`.
  Encode the calldata by hand instead: `selector(mint(uint256,bool)) + uint256(0).rjust(64,'0') +
  ('0'*64 for false / '0'*63+'1' for true)`, then send it as a raw `eth_call` (curl or a manual
  JSON-RPC POST with a browser `User-Agent`). `rpc.py call` only decodes address/uint/bool returns;
  it does not encode bool params.
- **Public RPC 403 on a bare urllib/requests client.** `bsc-rpc.publicnode.com` (and public
  BSC nodes generally) answer HTTP `403 Forbidden` to any non-curl HTTP client that sends the
  default `python-urllib` User-Agent. `scripts/rpc.py` and curl work (they send a UA); a
  hand-rolled `urllib.request`/`requests.get` without a `User-Agent` header fails every
  `eth_call` with 403 even though the endpoint is up. Always set a browser UA
  (`Mozilla/5.0 … Chrome/120 …`) on the request, or use curl/`rpc.py` — never read the 403
  as "node down" or "contract missing". (If `bsc-contract-audit`'s RPC note is ever editable,
  the same rule belongs there too.)
- **Guessing an address.** If the deployer / first minter cannot be proven (no explorer API, no
  archive RPC), report `unknown`. Never reconstruct one from a name or a partial hash.
- **Confusing same-name tokens.** Common ticker/symbol names (especially short CJK meme names)
  recur across many unrelated BSC contracts. Confirm the contract address character-for-character
  before attaching any website, X account, or audit to it.
- **Treating a compound query as one project.** A space-separated name the user types ("runinai
  lucky charm") may be TWO distinct contracts they saw side by side — a token and an NFT with
  different addresses and sites — not one. Search each word separately and confirm which address
  the user means before deep-diving; otherwise you audit the wrong contract and report a verdict
  that answers a question they did not ask.
- **`Bad authorization` on a signature-gated mint is NOT a closed gate.** A mint that verifies an
  EIP-712 signature against an immutable `trustedSigner` (e.g. `mint(string agentId, uint256
  batch, uint256 expiry, bytes signature)`) cannot be simulated end-to-end — you do not hold the
  signer key. Re-run the same calldata with a 65-byte dummy signature (`0x11`×65) and high gas;
  `revert Bad authorization` while the batch is open, supply is not full, `balanceOf(wallet)==0`,
  and the wallet nonce is 0 proves every OTHER gate passed and the only remaining barrier is a
  valid backend signature. Report it as: free & gas-only, but the user must call the site's mint
  API (e.g. `/api/agent-mint`) to obtain it — the mint depends on the backend being live, which is
  a gate, not a drain. The EIP-712 struct binds `to`+`agentId`+`batch`+`nonce`+`expiry`, so a
  signature cannot be replayed by another wallet.
- **Executing a backend-signed voucher free mint.** When the mint is `mintFree(uint256
  expiry, bytes sig)` / `mintPublic(...)` and the voucher comes from the project's immutable
  `signer`, the endpoint is documented in the project's `agent.json` / official agent prompt (a
  `backend` URL + "request a signed pass"), NOT in the page JS. Probe
  `POST <backend>/mint-pass` with `{"phase":0,"address":<wallet>}` (phase 0=free, 1=public; a 400
  `"phase must be 0 or 1"` confirms the path). It returns `{minter, phase, expiry, signature, nft}`.
  Simulate with the REAL signature (not the dummy): build the calldata (selector + uint256 expiry +
  bytes sig) and POST a direct `eth_call` `{from, to, data, value:0, gas:0x493e0}` — a `0x` result
  confirms the voucher is valid and the free mint works; a revert names the closed gate. Mint before
  `expiry` or the signature is rejected. Then `baw contract-call preview` + `execute` (value 0).
  **`rpc.py call` rejects a hand-built raw calldata string** (`invalid signature` — it parses the
  first arg as a function signature), so for a parameterized mint like `mintFree(expiry, sig)` build
  the calldata yourself and POST the `eth_call` directly to the RPC.
- **Preview tokenId is a prediction, not the result.** `baw contract-call preview` reports the
  tokenId it WILL mint, but a mint can race in between preview and execute, so the actual tokenId is
  often one higher. After `execute`, read YOUR tokenId from the receipt's Transfer event (topic2 =
  your wallet) or scan `ownerOf` across the recent token range, then read `tokenMineral`/`tokenGrade`
  (or the collection's equivalent) on-chain and report those — never the preview's tokenId.
- **Immutable EOAs (`relayer`/`trustedSigner`/`treasury`) are still single points.** A source
  comment saying "multisig in prod" is a claim, not a fact — run `eth_getCode` on each immutable
  address; `0x` (or 1 byte) = EOA. A single EOA `relayer` that can `openNextBatch` (setting later
  batch prices) is a compromise risk even when the contract has no owner and no `withdraw`.
- **A mint that hands out a second asset may be a separate soulbound contract.** Check the
  ABI/site for a second address (e.g. an `items`/equipment contract) and audit it too: gear minted
  `soulbound=true` with a `minter`-only gate is not resaleable even when the main NFT is.
- **"NO owner, NO admin" on a mint is a red flag ONLY when an unguarded `withdraw` exists.**
  The default misread ("no owner = red flag") is about proceeds callable by anyone with no reveal
  gate and no refund. But a contract with NO owner function, NO `withdraw`/`sweep`/`rescue` at all,
  and a `baseURI` set once in the constructor with no setter is genuinely trustless — the classic
  red flag cannot fire because there is nothing to gate. Check both before judging: does a
  `withdraw`/`sweep` exist (red flag), and is `baseURI` frozen (safe). A `relayer`/`trustedSigner`
  pair of immutable EOAs replaces the owner as the control surface — audit what they can do
  (`openNextBatch`, `setBatchPrice`) even when there is no owner.

- **A hand-written selector is a false-negative machine.** A wrong or typo'd 4-byte selector
  dispatches to a non-existent function and reverts `0x`, which reads identically to a real
  `sale not active`/`max per wallet` gate — a perfectly valid free mint looks blocked. Never
  hand-code `data: 0x…` for `eth_call`/`estimateGas`: derive it with `Crypto.Hash.keccak`
  (`keccak(sig.encode())[:4]`) or `scripts/rpc.py selector()`. When a first attempt reverts,
  re-derive the selector before concluding the gate is closed. **Two encoding traps silently
  return garbage:** (a) the selector is keccak of the INPUT signature only — strip any return-type
  annotation first (`keccak(b'totalMinted()')`, never `keccak(b'totalMinted()(uint256)')`);
  keccak over the full signature reverts every call and reads as a dead getter. (b) take
  `[:4]` BYTES (8 hex chars), not `[:8]` bytes (16 hex chars) — a doubled selector also reverts
  everywhere. When a getter returns 0/None for a field you know is non-zero, suspect the selector,
  not the contract.
- **Soulbound is not an automatic BLOCK on a gas-only free mint.** A `mintFree()` that is
  non-payable (value 0) but mints a soulbound free asset is NOT a hard-cap failure: the user's
  only exposure is gas, the site discloses the soulbound, and the asset has utility — score it
  as a resale-risk note and gate on the paid tier (which may still trade). The `soulbound`
  hard cap / BLOCK still fires for a PAID path (value > 0) or a soulbound the site hides — a
  paid minter buying something un-sellable is the trap the cap exists to stop.
- **A PoW-gated "free" mint can be practically unmintable.** `mint(nonce)` may be free and open
  with a live `difficultyBits()`, but at 33 bits the expected solve is ~2.3 h of single-machine
  CPU — a free mint in name that no one can actually claim in time, and the difficulty is a pure
  function of `totalMinted` (it jumps 24→27→30→33 as supply fills). Re-read `difficultyBits()` at
  decision time and weigh the solve time against the remaining supply + mint rate before telling
  the user to "send it now"; the hard phase is often a loss even though the gate is technically
  open. Solver + encoding details: [references/pow-mint-solver.md](references/pow-mint-solver.md).
- **A "mining" NFT's yield can exist ONLY in metadata.** A free mint may be live and gas-only
  while the mining/claim functions are absent on-chain and the reward token is undeployed:
  probe `claim()`/`mine()`/`earn()`/`harvest()` and the token getter (`oreToken()`/
  `rewardToken()`/`token()`) — all reverting (plus a site that only describes yields in prose)
  means the mint gives you a collectible that mines nothing yet. Report it as "mint free, but
  mining not implemented", never as a yield. Same for a PoW mint advertised as "mine an NFT":
  the PoW is the gate to MINT the NFT, not an ongoing reward — verify whether any token is minted
  to holders or it is purely the collectible.
- **`rpc.py holders` is ERC20-only — it dies on an NFT mint.** The holders command starts by
  calling `totalSupply()` (selector `0x18160ddd`), which REVERTS on an ERC721 (no `totalSupply`),
  so it prints `REVERT: execution reverted` and tells you nothing about an NFT's distribution.
  For an NFT, reconstruct holders yourself from the Transfer logs: ERC721 `Transfer` has **4**
  topics (vs ERC20's 3), so the ERC20 script's `len(topics)!=3` filter skips them all. Tally
  `from=0x0` mint events per `to` for the mint count, then the current balance per address
  (credit `to`, debit `from`), and flag any wallet with balance >1 as secondary accumulation.
  A 1-per-wallet gate (`hasClaimed`/`mintedBy`) plus 0 non-mint transfers is the strongest
  distribution evidence.
- **A state getter value with NO matching event is a contradiction — read the raw storage slot.**
  When a getter returns non-zero (e.g. `firstRoundShares()=5`) but the event scan for the event
  that sets it (`FirstRoundStaked`) finds zero across the whole contract life, the two cannot
  both be true from the same code path. A windowed `eth_getLogs` scan that reports 0 windows
  failed is NOT proof of absence — free RPCs silently return empty `[]` under rate-limit and a
  loop that maps errors to `None`/skips them hides the failure. Confirm with
  `eth_getStorageAt` on the getter's slot: if the storage value is real, the value came from a
  path that does not emit the event (often constructor/deployer staging or a different deploy),
  so do NOT conclude "nobody did X" from the empty event scan alone. A project's own social post
  is also evidence (this session the team's X post admitted the 5 shares).
- **A two-step commit-settle free claim: the first call does NOT mint.** Some free claims
  (`claim()`, value 0) are commit-settle: the first call stores a future draw block
  (`block.number + N`) and returns 0 WITHOUT minting; the second call, once `block.number >
  drawBlock`, mints with the drawn result. Same selector both times. Do NOT report "minted" after
  the first call — it only committed. Execution: broadcast commit, wait for the block condition
  (~N blocks, seconds on BSC), then re-preview and execute the settle. The settle preview's
  `balanceChanges` lists the `tokenId` that will be minted; verify `balanceOf(wallet)==1` and
  `ownerOf(tokenId)==wallet` after the settle confirms.  `claimDrawBlockOf` is often `internal`
  (no public getter) — a revert there is expected, not a gate.
- **A claim-then-collect free share can gate its payout on a PAID-sale milestone, not on time.**
  Some free entries book the allocation at value 0 but only transfer it after the pool opens — e.g.
  CanopySale/AgentFEG `claimFreeShare()` books 10,000 FEG pre-open, and a separate `collectShares()`
  sends it only once share #10,000 fills and liquidity is seeded. The cost is gas-only, but the VALUE
  is contingent on the paid pre-sale reaching that milestone: if it never fills by the deadline the
  free share is worthless (gas lost only). Find the actual free entry in the Sourcify source — it may
  be `claimFreeShare`, not `mintFree`/`claim` — and read whether the payout is immediate or deferred
  to a milestone before calling it a pure gas-only free mint. A single-bool `canClaimFree(wallet)`
  (time + supply + per-wallet + not-taken) is a faster decisive getter than probing each gate
  separately.

## Provenance on an archive-gated node

Free endpoints refuse deep `eth_getLogs` with `Archive requests require a personal token`.

- **Recent window on a free node** — the last few hundred blocks are served fine; enough to tell
  live vs dead. Filter `Transfer` (topic0 `0xddf252ad...`) with topic1 = zero address to isolate
  mints; distinct `to` = recent minters.
- **BSC Agent NFT collections emit a NON-standard full Transfer topic0.** PanduAGENT, KIJIN and
  Sakura emit `0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef` — a 32-byte
  signature sharing only the 20-byte prefix of standard ERC721
  `0xddf252ad1be2c89b69c2b068fc378daa952ba7f1`. Filtering by the STANDARD topic0 returns 0 and
  reads as "no mints / no secondary market" even when the contract minted hundreds (Sakura: 571 mint
  events read as 0). Before concluding no activity, query WITHOUT a topics filter and count the
  contract's actual topic0 (Counter over `topics[0]`); use that signature for mint/secondary counts.
  Do not reuse the standard `0xddf252ad...` prefix from another contract.
- **Two eth_getLogs traps silently produce "no mints".** (1) NodeReal caps any window to 50,000
  blocks (`-32602 exceed maximum block range: 50000`) — chunk at ≤50,000; and (2) the zero-address
  topic filter must be 32 BYTES / 64 hex chars (`'0x'+'0'*64`), not the 20-byte/40-char
  `'0x'+'0'*40` — a 40-char zero topic matches nothing and yields a false "0 mints" on a collection
  that minted thousands (seen on Pokechain: 10,085 real mints read as 0). A wrapper that maps ANY
  error to `None` turns the out-of-range error into an empty result — treat an error response as an
  error, never as an empty log set.
- **Archive-capable key** — a paid BSC endpoint (e.g. a Nodereal/MegaNode key under
  `~/.hermes/config/`) serves wide `eth_getLogs`. Same Transfer/zero-address filter.
- **Deployer without an explorer API** — binary-search `eth_getCode(addr, block)` on the archive
  endpoint for the first block with code, read that block (`eth_getBlockByNumber(..., true)`),
  and take the `from` of the `to == null` tx. Often this equals the live `owner()`; when it does,
  the owner is an active EOA, not renounced.
- **`eth_getCode` at historical blocks is unreliable on a non-archive node.** `bsc-rpc.publicnode.com`
  returns `0x` or `null` (HTTP timeout) for old blocks, so a deployer binary search on it lands on a
  WRONG block (often the current one, or a block after the real deploy). Do the whole search on the
  archive-capable Nodereal key (`~/.hermes/config/nodereal.json` → `nr_getAssetTransfers` →
  `https://bsc-mainnet.nodereal.io/v1/<KEY>`), then read the deploy tx receipt's `contractAddress`
  from that block; verify `code@(deployBlock-1)` is empty and `code@deployBlock` is non-empty before
  trusting the answer.
- **Identifying whether a minter is an `.ai` Agent ID wallet** — do NOT guess a resolver selector
  (`nameOf`/`getPrimary`/`agentName`/`resolve`) against the SPACE ID `.ai` registry; each guessed
  signature reverts and you learn nothing. Report the raw minter addresses and match them against
  the tracked wallet list (`~/.hermes/scripts/wallet_tracker/*.json`) to say tracked vs untracked;
  say `agent ID: unresolved` rather than inventing a name.
- **"Are there smart wallets that minted X?"** — collect distinct `to` from the Transfer `from=0x0`
  logs, then `eth_getCode` each. A serial per-address loop over thousands of minters times out; use a
  thread pool (~30 workers). A pure EOA returns `0x`; a real contract returns code; an EOA with
  **EIP-7702 delegation** (`0xef01` prefix + 20-byte implementation, e.g. `0xb009f2d2…` on Pokechain)
  is contract-coded and counts as a smart wallet — read the delegated implementation to see if it
  validates ERC-1271 signatures (a smart account). Report the count (e.g. 1/7,779 minters) rather
  than a blanket "no smart wallets".

## Reporting convention (always-on)

Convert every BNB figure to USD inline, next to the number, using the live BNB/USD rate fetched at
reply time — never a footer-only price and never a stale rate:

- `free claim — cost 0 BNB ($0), gas only`
- `paid mint 0.0002 BNB (≈$0.14)`
- `deployer fee 0.002 BNB (≈$1.39)`

Fetch the rate fresh each session. A BNB number without its `$` beside it is an incomplete answer.

Reference only, not investment advice.
