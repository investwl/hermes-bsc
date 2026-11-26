---
name: fastmint-fcfs
description: Use when the user says "mint free jam HH:MM", "fcfs", "gas", "gausah riset", "mint cepat", or wants a free/paid FCFS mint, claim, or share sale fired the moment it opens from the Binance Agentic Wallet (baw) on BSC, with broadcast inside 5 seconds of the open. Fast recon -> bench -> fire -> report, no long research.
---

# Fast FCFS mint (Binance Agentic Wallet, BSC 56) — target: broadcast < T+5s

`SKILL_DIR` = the folder holding this file (on this machine `~/.hermes/skills/fastmint-fcfs`).
Everything runs through `./fastmint.sh` from `SKILL_DIR`: `bench`, `recon`, `fire`, `logs`, `locks`.
Full docs: `README.md` (English) | `README.id.md` (Bahasa Indonesia).

> Auto-update: a cron job (`fastmint-github-updater`, daily 00:00 WIB, `~/.hermes/scripts/fastmint_updater/run.sh`) pulls `github.com/setyamickala/fastmint-fcfs-agentic`, audits every new version (see `untrusted-tool-review` → Auto-update from a repo), and installs only on a clean verdict. After any update, re-check the `SKILL_DIR` line here — the repo ships it as `~/Claude/.agents/...` and the updater copies it verbatim, undoing the local path patch.
Speed matters, so skip deep risk research unless the user asks. The safety rails below are never skipped.

> Voucher mints: for a `mintFree(expiry, sig)` that needs an off-chain backend voucher (already-open,
> not FCFS-timed), see `references/backend-voucher-mint.md` — find the backend `/mint-pass` endpoint,
> fetch the voucher, verify via `eth_call` before broadcasting, then run the `baw preview → execute`
> step below.

## Smart-wallet triage (user preference — decide the path first)

When the user says "check the smart wallet for <project> first": batch-check the asset's `balanceOf`
across the tracked list with **concurrent single `eth_call`s** (ThreadPoolExecutor) — `publicnode`
rejects batch JSON-RPC with HTTP 403 and then throttles even single calls; use `rpc-bsc.48.club` /
`bsc.rpc.blxrbdn.com` for the batch scan. The tracked list + batch-scan recipe live in the
`crypto-alpha-monitoring` skill (its wallet-tracking reference).

**Standing FAST_MINT rule (user, supersedes the score gate for the ≥2-wallet case):**
- If **≥2 tracked smart wallets** mint the contract (`smart_wallet_mint.mint_count >= 2`) → take the
  fastmint path and **mint directly WITHOUT consulting the score**, but only when BOTH hold:
  the mint is a verified gas-only FREE path (`mint_ok` value-0 sim OK, `quote(wallet,1)==0` or
  `freeLeft>=1`) AND the contract is safe (`verification_status == exact_match`, no harmful
  `owner_powers` (withdraw/pause/blacklist/teamMint), not `paused`, not a proxy). This is the
  pipeline `smart_wallet_fastmint()` verdict `FAST_MINT`.
- If ≥2 wallets mint but the contract is NOT safe (paid path / non-exact source / harmful owner
  powers / paused / proxy) → verdict `FAST_MINT_REJECT`, do NOT mint, report the reason.
- If <2 wallets → run the normal audit (`bsc-contract-audit`) and mint only if the score gate
  passes (user's stated threshold).
- The FAST_MINT path does NOT require X/website/launch-curve pass — only contract safety + a real
  free path (the user's explicit instruction). It still requires a free path: never fire `--value >0`
  on it. Verify the free path on-chain (`quote(wallet,1)==0` or `mint(1)` value-0 `eth_call` OK)
  before `fire`; a value-0 sim that reverts on a paid mint is the reject signal, not a retry.

This rule is implemented in `~/.hermes/scripts/mint_audit_pipeline.py` (`smart_wallet_fastmint()`)
and enforced by the smart-wallet-tracker cron prompt — the agent fires FAST_MINT verdicts directly
via `./fastmint.sh fire --value 0`, no confirmation pause, no score check.

- **Mint detection must use the contract's OWN mint event, not `Transfer(from=0x0)`.** A
  share-subscription / share-sale contract (AUGENT 2026-11: `claimFree()` + `mint(uint256)`
  payable, free shares "booked first, token after pool opens") is NOT an ERC-20/721: it emits
  NO `Transfer(from=0x0)` at all, so a smart-wallet scan keyed on that event returns 0 even when
  hundreds of wallets claimed. Before counting minters, read the Sourcify ABI event list
  (`?fields=sources,metadata` → `.metadata.output.abi`) and pick the mint/claim event it actually
  emits (`Minted(address,uint256,uint256)`, `FreeClaimed(address,uint256)`, `Purchased(...)`, …),
  compute its topic0 with keccak, then scan THAT topic and dedupe the indexed wallet arg. A 0
  count against `Transfer(from=0x0)` on a verified contract is a "wrong event" signal, not
  proof of no activity.
- **A reverting registry getter is NOT proof the user lacks an Agent ID — sim the gated function.**
  On the SPACE ID `HandleRegistry` (0x60B9…22f, `name()="SPACE ID Agent ID"`), direct
  `balanceOf(address)`/`handleOf(address)` `eth_call`s revert `execution reverted` at every
  public RPC (and `ownerOfHandle(handle)` can return 0x0 for a handle the user does hold), while
  the SAME wallet's `claimFree()` value-0 `eth_call` through the consuming contract succeeds —
  because the contract calls the registry in its own context. So the authoritative eligibility
  proof for an agent-gated free mint is the value-0 sim of the gated entrypoint itself
  (`claimFree()`/`mint(1)` → `0x`), NOT a direct read of the registry. Don't tell the user they're
  ineligible, and don't drop a `NoAgentId` verdict, from a registry getter that reverts.

## Safety rails (never skip)
- Fire only on the user's explicit command for this mint ("mint free jam 23:00", "gas", "ok"). A link alone is not a go-ahead.
- Free mint = `--value 0`. A paid mint needs an amount the user stated. Pass it as `--value` and `--maxValue` (cap). fire.js refuses value > maxValue and refuses value > 0 without a cap.
- One broadcast only. fire.js writes `runs/lock_<hash>.json` before execute and refuses the same call again. Never auto-retry after execute, even on an execute error or a reverted tx. Delete a lock only on the user's explicit new command.
- Never run `baw auth signin` yourself. If status is not CONNECTED, stop and ask the user. Never ask for a private key, seed phrase, or website session token.
- Never work around Binance risk blocks (351803), RISK flags, or allowance/authority changes in the preview. Stop and report.
- Use only the connected wallet. `bench --live` and any real execute cost gas: only on the user's explicit OK.

## How the < 5s path works (measured on this machine, 2026-11-11)
| step | cost | note |
|---|---|---|
| block with ts ≥ start is sealed and seen | ≈0.4–0.9s after ts | BSC blocks ≈0.5s; WS newHeads from publicnode/drpc + HTTP head poll on the 3 fastest RPCs |
| `baw contract-call preview` | ≈0.55–0.75s | backend simulates; fails with 351805 until the mint is open; requestId lives 300s |
| `baw contract-call execute` | ≈0.7s (measured 707ms) | signs and broadcasts; returns txHash |
| inclusion | ≈0.4–0.5s | next block (measured: block ts 0.36s after execute was sent, receipt 0.54s after broadcast) |

fire.js does not wait for one thing to confirm before trying the next. Three triggers all launch previews, spaced `--gap` 350ms, max `--inflight` 3:
1. **clock**: at the NTP-corrected start time (`--clockFire 0`), before any block confirms. If the backend's state is not open yet the preview fails cheaply (351805) and the next trigger retries.
2. **head**: a block with timestamp ≥ start (WS or poll).
3. **eth_call OK**: a pre-simulation from the wallet succeeds on any of the 4 fastest RPCs (`latest` and `pending`, every 100ms).
Clock and head only run during the `--burst` window (3s after start, ≈8 previews). After that only eth_call OK launches a preview, so a sale that opens late is not spammed into `--maxPreviews`; the eth_call spin keeps watching until `--timeout`.
The first preview with `simulationCode 000000000` is executed once; others are ignored. Measured 2026-11-11 (dry-run + one live 0-value tx): clock trigger T+0.01–0.08s, head trigger T+0.25–0.55s, preview 0.45–0.8s, execute 0.7s, inclusion 0.4–0.5s. Expected when the backend's node sees the open state on the first block: broadcast ≈ T+1.3–2.0s, included ≈ T+1.8–2.5s. Old sequential flow was T+5–6s.

## Flow
0. **Env check (once per session, ~10s):** `./fastmint.sh bench`. It ranks RPCs, measures WS head delay, clock offset, baw status/devMode/session, Agent ID, and preview latency with a harmless read-only calldata. Fix anything red before promising a time:
   - `UNCONNECTED` → ask the user to sign in (`baw auth signin --json` only on their OK, then `auth verify --qrCodeId`).
   - devMode OFF/expired (351802/351804) → user enables it in Binance App (Agentic Wallet → Settings → Developer Mode).
   - Node TLS `UNABLE_TO_GET_ISSUER_CERT_LOCALLY` → `./fastmint.sh bench --ca` builds `~/.config/certs/system-ca.pem` from the macOS keychain; lib.js auto-loads it.
   - `SSL_ERROR ... altnames: internetbaik.telkomsel.com` or DNS answering `internetpositif.id` → the ISP hijacks DNS for binance.com. The user must use encrypted DNS (Cloudflare 1.1.1.1 app in DNS-only mode) or a VPN. Do not change system DNS yourself.
1. **Recon (~5–10s):** `./fastmint.sh recon <site-url>` (add `--contract 0x..` if the CA is known). It fetches HTML, JS bundles and agent docs (llms.txt, skill.md, handbook.md…), extracts addresses, chainId, mint fn names, ABI sigs and unix times, runs eth_getCode, loads the Sourcify ABI (or the site-bundle ABI filtered to selectors in the bytecode), reads the view getters (0-arg, `(wallet)`, `(agentId)`), and prints MINT CANDIDATES with guessed args, calldata, an eth_call sim and a ready `fire:` command with `--start` taken from the start getter when found (`START HINT`).
   - Read: start time, free left, price, per-wallet limit, `agentIdOf(wallet)`.
   - **`config.json` / `skill.md` / `llms.txt` → `agent-skill.md` are the authoritative address source, not the HTML grep.**
     Agent-dapp sites routinely publish the mint contract under `config.json` (`nft`/`token` field),
     in the site's `skill.md`, or in `llms.txt` which links to an `agent-skill.md` carrying the full
     contract table (observed 2026-11-15 PXIO: no `0x` in HTML or `app.js`, all 8 addresses came from
     `llms.txt` → `agent-skill.md`); a "contract not listed on site" verdict from an HTML-only grep is
     a FALSE POSITIVE when `config.json`/agent docs list it (observed: tracker AVOID'd Pickhash on "not
     listed" while `config.json` carried `nft:0x2296…`) — check `config.json`/agent docs before
     trusting a site-mismatch AVOID.
   - **When HTML has no `0x` AND no config/agent-docs either, follow the JS import chain, not the
     HTML grep.** Agent-dapp frontends split contracts into a chain of ES modules: the entry bundle
     (`/assets/<name>-<hash>.js`) `import`s a shared shell (`drop-shell-*.js`, `engine-*.js`,
     `units-*.js`), which carries the real `{token, nft, presale, claim, vault}` address map and the
     ABI signature strings (`"function claim()", "function claimable(address) view returns (uint256)"`).
     Fetch each module the entry imports (`grep -oE '"[^"]*\.js"' entry.js`), then grep the shell
     for `0x[a-fA-F0-9]{40}` and for quoted `function <name>(` signatures to identify which address is
     the claim/mint contract (the one whose ABI has `claim()`/`claimable()`/`mint()`). A `claim()`
     contract is NOT the NFT — the NFT is a separate `nft:` field; the claim contract is the one with
     the claim/claimable/presale getters. Verify by `eth_getCode` on each candidate address (observed
     2026-11-18 CLAF: `claim.claf.markets` HTML had no address; the full address map came from the
     `drop-shell` module's `S={token,nft,presale,claim,vault}` object).
   - **Sourcify API v1 is removed; the ABI comes from the v2 `fields=` endpoint.** The old repo path
     `repo.sourcify.dev/contracts/full_match/56/<addr>/metadata.json` 404s with "API v1 is removed".
     Use `curl -s "https://sourcify.dev/server/v2/contract/56/<addr>?fields=sources,metadata"` and read
     the ABI from `.metadata.output.abi` (source files under `.sources`). The match-status endpoint
     (`.../server/v2/contract/56/<addr>` without `fields=`) still works and returns `exact_match`.
   - **Arithmetic-question free gate.** If recon shows `questionFor(wallet)` returning `(a, b, op)`,
     the free mint is `mintFree(answer)` where op 0 = a+b, 1 = a-b, 2 = a*b (read the source to confirm
     the op map; it is per-wallet, `pure`). Solve it, then sim `mintFree(answer)` value 0 — a
     `WrongAnswer` revert with answer=0 is EXPECTED (your placeholder answer is wrong), not a dead
     gate; the `0x` success with the solved answer is the real proof. The site prompt often says
     "show a preview + wait for my confirmation" — for a verified gas-only free mint the user's
     standing auto-mint rule wins (no pause); report after, don't gate.
   - Arg guesses: inviter/ref → 0x0 unless the user gave one; agentId/id → `$agentId`. The Agent ID registry 0x60B9262456dE011F7d15a54CdD8c48bAaa8B022F is NOT ERC-721-enumerable (`tokenOfOwnerByIndex` reverts), so derive the id from the handle instead: `handleOf(wallet)` → `tokenId = uint256(keccak256(handle))`, and confirm `ownerOf(tokenId) == wallet` before passing it as the id arg; qty → 1; deadline → `$now+1800`; minTokens → 0.
   - Args that change at open (`expectedStart`, `totalMinted+1`, `nextId`) → use dynamic args so they are re-read right before every preview: `{"getter":"totalMinted()","add":1}`, `{"getter":"saleStart()"}`, `"$now+1800"`, `"$agentId"`, `"$wallet"`.
   - **Ethereum selectors are Keccak-256, NOT FIPS SHA3-256.** `hashlib.sha3_256(b'sig()').hexdigest()[:8]` silently emits the WRONG selector → every eth_call returns `None`/`0x` and you waste a cycle reading it as a "revert". Use `Crypto.Hash.keccak` (pycryptodome) or the audit skill's `scripts/rpc.py selector`; confirm one call before trusting a batch.
   - A sim before start usually reverts `NotStarted` (fine). `SoldOut`/`FreeGone`/`AlreadyTaken`/`AgentIdRequired` → stop and tell the user. To confirm the calldata/args are CORRECT (not merely present) before trusting a pre-open sim, eth_call the exact calldata and decode the 4-byte revert selector against the contract's custom errors: a gating error (`MintNotStarted` 0x06290e4e / `NotStarted` / `NotOpen`) means the args are right and it will work at open; a wrong-arg error (`InvalidIdentity` 0x178423dd, `StaleQuote` 0xb915daf5, `WrongAnswer`, `InvalidInput`) means the args are wrong even though it also "reverts before start" — fix them, do not fire.
   - **A recon `sim(value 0)` that reverts does NOT mean the mint is paid.** When recon cannot resolve the sender (header prints `agentId NONE`, sims from a placeholder), a value-0 sim can revert spuriously (observed `ERC721InvalidOwner`) on a mint that is actually free. Confirm with the per-wallet price getter before trusting recon's `PAYABLE` verdict: `mintPriceFor(wallet, 1)` → 0 wei = free; then re-sim the exact calldata with `"from":wallet, "value":"0x0"` — a `0x` result is the real proof. Only treat it as paid if the price getter is non-zero.
   - **When the ABI offers both `freeMint()` and `mint(qty)` for a "first mint free" mint, trust `mint(1)` value 0 over `freeMint()`.** The site `skill.md`/ABI may advertise `freeMint()` as the free entry, but on-chain `freeMint()` can revert `0x` even while `mintStatus` says `open && freeAvailable && !hashRequired` and `quote(wallet,1)==0` (observed: Pickhash mode 1 — `freeMint()` reverted empty, `mint(1)` value 0 with 200k gas returned `0x` and minted). The real free proof is `quote(wallet,1)==0` AND a `0x` value-0 sim of `mint(1)`. A reverting `freeMint()` is NOT a dead/paid gate — sim `mint(1)` value 0 (and `hashMint(nonce)` when `hashRequired`) before deciding.
   - **A "first mint free" site framing is VOID once the free pool is exhausted.** The per-wallet
     price getter can read 0 for a fresh wallet while the GLOBAL free pool is already fully claimed —
     then `freeFor(wallet,1)`/`freeLeft(wallet)` returns 0 and the value-0 sim reverts
     `WrongPayment`/`FreeGone`. Always read BOTH the per-wallet allowance (`freeFor`/`freeLeft`/
     `quote(wallet,1)`) AND the global pool (`freeClaimed` vs `FREE_SUPPLY`/`FREE_PER_WALLET`).
     `freeFor>0` (or `quote==0`) AND a `0x` value-0 sim is the only proof of a real gas-only path;
     a mint with `mintOpen=true` but `freeFor==0` is now PAID regardless of the site copy. This bites
     the agent-NFT-launch template (Lumigeisha/Fangcount/Zapcourier family) hardest:
     `freeClaimed == FREE_SUPPLY` (866/866, 712/712 observed) with a live paid tier at `PRICE`.
   - **Timed free claim via cron (autonomous fire).** For a known open time (unix), schedule the
     cron one-shot ~60s BEFORE the open (e.g. 16:59 for a 17:00 open) so `fire.js` finishes its
     prechecks and is already spinning `eth_call` at T — the <5s fast path needs fire.js in the
     wait state, not starting at T. Before the fire, verify the contract-specific eligibility
     getters (`openedAt()==0`, `agentIdOf(wallet).ok==true`, `idUsed(id)==false`, `canBook(wallet).ok
     && !paid` / `nextSeatPaid()==0` for seat-counter claims); a pre-open gate revert is expected,
     a terminal revert (`FreeGone`/`AlreadyTaken`/`idUsed`) stops. An autonomous cron cannot scan a
     QR — BAW must already be signed in AND its session valid at fire time; if not, the job reports
     UNCONNECTED and waits for the user. The cron no_agent script timeout is `HERMES_CRON_TIMEOUT`
     (default 600s) and is INACTIVITY-based, so a `fire.js` actively spinning through the open is
     not idle-killed.
2. **Rehearse (always, ~15s):** same command with `--dry` and `--start` **~15s ahead as a unix timestamp** (the parser rejects `now+15s`). It does everything up to preview and stops. Use a NEAR-FUTURE start, not the real mint open time: a `--dry` whose `--start` is far ahead just spins `eth_call` on the pre-open `NotStarted`/351805 wait until `--timeout` and looks like a hang — the pre-open spin is normal and the `call = ...` line is what you are checking, so kill the far-future dry run and rerun with `--start` ~15s ahead instead of burning a timeout on it. Add `--gateSim` when the call is already mintable, so eth_call OK before start is ignored and the rehearsal shows the real timed path (3 runs 2026-11-11: clock trigger T+0.05s, head T+0.17–0.50s, previewOk T+0.62–0.76s → with measured execute 0.68s and inclusion 0.77s that is broadcast ≈T+1.3–1.5s, included ≈T+2.1–2.2s; add ≈0.4s if the backend's node sees the opening block one preview later). A preview `351805 sim failed` → wait is the normal pre-open result; `ok` means the call is already mintable. Check the `call = ...` line decodes to the intended function and args.
3. **Fire:** run in the background (Shell `run_in_background` / `block_until_ms: 0`) so the chat stays responsive, then report the log path:
   ```bash
   cd "$SKILL_DIR"
   # free mint at 23:00 WIB
   ./fastmint.sh fire --to 0xSALE --data 0x195ad114 --start 23:00 --label feg_free
   # signature encoding, static args
   ./fastmint.sh fire --to 0xSALE --sig "claimFreeShare()" --start 23:00
   # dynamic args (Agent ID + deadline re-read at every preview)
   ./fastmint.sh fire --to 0xSALE --sig "mintFree(uint256,uint256,uint256,uint256,address)" --args '["$agentId","1","0","$now+1800","0x0000000000000000000000000000000000000000"]' --start 21:00
   # arg that must equal a counter at open
   ./fastmint.sh fire --to 0xSALE --sig "mint(uint256)" --args '[{"getter":"totalMinted()","add":1}]' --start 1794330000
   # paid (user said: 2 shares at 0.005 = 0.01 BNB)
   ./fastmint.sh fire --to 0xSALE --sig "buyWithBnb(uint256,address,uint256)" --args '[2,"0x0000000000000000000000000000000000000000",0]' --value 0.01 --maxValue 0.01 --start 23:00
   ./fastmint.sh fire ... --dry          # rehearsal, stops before execute;  --noPreview stops before preview
   ```
   What fire.js does: NTP clock sync → prechecks in parallel (CONNECTED, devMode, code at `--to`, balance ≥ value+gas, no lock, ABI for revert decoding) → waits (re-checks session at T-20s, re-ranks RPCs and re-syncs clock at T-10s) → at T-3s (`--lead`) opens WS heads and spins eth_call → previews on the triggers above → one execute → receipt → `TIMELINE` line with T+ offsets for trigger/preview/execute/broadcast/included.
   - Not-started reverts (NotStarted/NotOpen/NotLive/TooEarly/Paused…) and 351805 sim failures are retried until `--timeout` (600s). Unknown reverts are retried until start+`--grace` (10s). Terminal reverts (sold out, gone, already, agent id, not eligible, expired, payment low…) stop at once; before start only the hard ones (sold/gone/already/agent/eligible/expired/ended) count.
   - Guards on the preview that is executed: `--expectNft <n>` executes only if exactly n Erc721/Erc1155 from `--to` arrive in the wallet (use it whenever the user states how many NFTs they should get). Value/cap, allowance, authority and RISK checks are always on.
   - Tune: `--waitOn`/`--fatalOn <regex>`, `--once` (one preview, one execute), `--noEager`, `--clockFire -1` (no clock trigger), `--gasLimit` only if the user asked, `FASTMINT_RPCS=` / `FASTMINT_WS=` overrides.
   - No `--start` = fire now (for a mint that is already open). Live example 2026-11-11, Pocket Moons `mint(2)` free: eth_call OK +35ms → preview 564ms → execute 683ms → BROADCASTED at +1.2s → included +0.77s later. Total 2.0s from trigger to receipt.
   - Logs: `runs/<stamp>_<label>.log` (WIB + T+ offsets), preview/exec/receipt JSON beside it. `./fastmint.sh logs` tails the latest.
4. **Report:** tx hash, status, BscScan link, the TIMELINE line, what was received (re-run recon or read the getters), and the log path. If it stopped: the decoded revert and what it means.

## Troubleshooting
- **UNCONNECTED / session error / SSL_ERROR mid-fire:** stop. Tell the user. Only on their OK run `baw auth signin --json`, then `auth verify --qrCodeId <id>` after they approve in the Binance App.
- **Developer Mode off/expired (351802/351804):** user enables it in the Binance App, then re-run.
- **NotStarted forever / 351805 forever:** start time wrong? Compare contract getter vs site. Did the team move the start? `--timeout` long enough?
- **Sold out / FreeGone / FreeSoldOut:** terminal. Do not switch to a paid mint without the user's explicit "ok paid" + amount.
- **AgentIdRequired / NotEligible:** wallet has no Agent ID (`handleOf` empty) or the contract needs the id arg → pass `"$agentId"`.
- **AlreadyTaken / AlreadyClaimed:** this wallet or Agent ID already claimed. Done.
- **Inviter args:** 0x0 or the user's ref. Often bound on first mint and immutable, so ask if unsure. Never self-invite where forbidden.
- **PaymentLow / WrongValue:** value must equal price × qty (read the price getter). Re-confirm the amount with the user.
- **Preview RISK / 351803:** stop and show the risk text. Do not bypass.
- **PENDING_CONFIRMATION:** the user must approve in the Binance App. Do not resend.
- **NFT `mint(qty)` needs a higher gas ceiling than the default.** An eth_call sim at 100k gas errors as out-of-gas while 200k+ succeeds (observed: ERC-721 `mint(1)` value 0, gasUsed 169088 — pass `--gasLimit 300000`, a safe ceiling not a bypass; the tx still simulates at that cap). A 100k-cap sim that errors is not a revert; re-sim with a higher gas before reading it as a block.
- **A `351805` preview on an ALREADY-OPEN mint can be backend out-of-gas, not a gate.** BAW preview runs its own simulation at a default gas cap; a mint that does real work in `_mint` (reveal processing, a bonus ERC-20 transfer inside mint) can fail `351805` at the default cap while the same calldata succeeds in a direct `eth_call` from the wallet. Observed 2026-11-15 (PXIO Miners `mint(1)` free): `eth_call` value 0 → `0x`, BAW preview without `--gasLimit` → `351805`, same preview with `--gasLimit 300000` → `simulationCode 000000000`. Before reading `351805` on an open free mint as a block or "not open yet", re-run the preview with `--gasLimit 300000`.
- **Execute error / no receipt:** do NOT retry. `baw wallet tx-history --json` and `baw wallet tx-lock --json`, then report.
- **"gave up after N previews":** the backend kept failing simulation while eth_call said open → state mismatch between Binance's node and public RPCs, or args wrong. Check the preview JSON in `runs/`.
- **The preview's predicted tokenId is not final.** The backend `balanceChanges` tokenId is what it
  simulated at preview time; interleaved mints move the counter, so your real tokenId can differ by
  ±N when your tx lands (observed +1). After mining, find YOUR token by scanning `ownerOf` around
  the predicted id (±5) for your wallet and report that — never the preview's id.
- **Slow / rate-limited RPC:** `FASTMINT_RPCS="https://rpc-bsc.48.club,https://bsc.rpc.blxrbdn.com,..."` replaces the pool. drpc/ankr/llamarpc public endpoints are rate-limited or need keys; not in the default pool.
- **Premium RPC with a key:** put it in `SKILL_DIR/.env` (git-ignored, mode 600, never in SKILL.md or logs): `FASTMINT_RPCS_EXTRA=https://...` and `FASTMINT_WS_EXTRA=wss://...`. The launcher sources `.env`; the endpoint is prepended to the pool and still auto-ranked, hosts are masked in logs. On this machine a QuikNode BSC endpoint is configured there (2026-11-11: 31ms, WS head delay median 0.45s vs 0.56s publicnode, no rate limit at 20 req/s or a 60-burst).
