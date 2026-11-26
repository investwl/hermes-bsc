# whalecalls.club signal feed (candidate-discovery source)

An open, no-auth JSON feed of whale/FOMO trade signals that surfaces fresh BSC token
contract addresses with narratives. Feed its `token` (BSC CA) into `audit_batch.py`
as additional candidates alongside X watcher and wallet-tracker output.

## Endpoints (all public, NO login)

| Endpoint | Returns | Notes |
|----------|---------|-------|
| `GET /api/state` | `{"events":[...]}` | Snapshot ~278 live events (~400KB). Poll + diff by `id`/`capturedAt`. |
| `GET /api/history` | `{"items":[...]}` | Last ~100 events (whale thesis + swaps). |
| `GET /api/rankings` | tracked whale accounts + PnL all-time | frankdegods #1 (~$2.3M) etc. |
| `GET /api/directory?platform=x` | X account directory | `directoryOnly`/`directoryArchived` flags. |
| `GET /api/workspace` | — | **Requires login** — skip. |

Base `https://whalecalls.club`. It is a JS SPA; `web_extract` only returns the shell
text. Go straight to the API with `curl`/`httpx`, never scrape the rendered page.

## Discovering endpoints in an unknown JS SPA (generalizable)

The highest-value endpoints are often NOT under `/api/` and appear nowhere in the
rendered HTML. `/launchpad-data` was only findable in the JS bundle. To find an SPA's
real data sources:

1. Pull the page HTML, list its `<script src>` (and any `*.bundle.js?v=...` link).
2. Download each bundle and grep for every fetch target — this surfaces all endpoints
   regardless of their URL prefix:
   `grep -oE 'fetch\("[^"]+"' bundle.js | sort -u`
3. To tie a specific UI filter/tab to its backing endpoint, grep the hash router first,
   then chase the data variable it populates:
   - `grep -oE 'location\.hash === "#<name>"[^;]{0,120}' bundle.js` → the handler it
     triggers (e.g. a call to `open()`).
   - Find what that view renders from (e.g. `m2.rows`) and grep for the fetch that
     assigns it — endpoints may live outside `/api/` (`/launchpad-data`, not
     `/api/launchpad`).
4. Confirm each candidate endpoint returns JSON with no auth before relying on it
   (`curl -sL --max-time 25 "<url>" -H "Accept: application/json"`); the `/api/workspace`
   class returns `{"error":"Login required"}` — skip those.

Do not guess endpoint names from the URL bar or hash; read them out of the bundle.

## SSE trap (do not use stream)

`/api/state?stream=1&delta=1&compact=1` is an SSE stream that NEVER closes — a plain
`curl` hangs until timeout. `?delta=1` WITHOUT `stream` returns the full snapshot anyway
(no delta), so do not rely on delta: fetch `/api/state` plain and diff by `id` yourself.
The snapshot is small enough that a full re-fetch per poll is fine.

## Event types (filter by `chain`)

`chain` values seen: `bnb`, `solana`, `robinhood`, `ethereum`, `unknown`.

- **`y_anomaly`** (mostly `bnb`) — the highest-value type. Curated anomaly: `token` =
  real BSC CA, `ticker` = symbol, `comment` = full narrative, often with `CA:` + FOMO
  buy-window data ("30m, N accounts net buy ≥ $25") + X status / GMGN source link
  (e.g. `x.com/binance/status/21099478`). `marketCap`, `reviewStatus`, `stage`, `capturedAt`.
- **`callout`** — named-trader calls; some explicitly gas-only (e.g. ZELQOR
  "这个 只要GAS 立马就可以卖") — these match the gas-only mint policy directly.
- **`thesis`** / **`swap_buy`** / **`swap_sell`** — whale trades on bnb tokens with `usd`,
  `positionPnlPercent`, `positionState`; `comment` often carries the tweet/url.
- **`tweet`** — mostly Arkham feed noise; filter out unless you need it.

## Polling recipe

1. `GET /api/state` → keep only `events` where `chain == "bnb"`.
2. Dedupe by `id` against a persisted seen-set (state file under `~/.hermes/scripts/`).
3. For each new event, take `token` (BSC CA) + `ticker` + `comment` → candidates for
   `audit_batch.py`. Store narrative + source link for the report.
4. Optionally rank by FOMO convergence count (parse "N 个账号" from `comment`).

## Caveat: type of contract

Most `y_anomaly` CAs are community-borrow **memecoin** tokens, not NFT mint contracts.
That is fine — the audit gate decides: a CA with no `mint()`/`mintFree()` scores AVOID
and is skipped, so no wasted gas. Do NOT pre-judge as mint; let the audit decide.
`callout` gas-only entries are the most on-policy (free mint, immediately sellable).

---

# BIA-AI feed (`#bia-ai` → `/launchpad-data`)

`https://whalecalls.club/monitor#bia-ai` is NOT a filter over `/api/state`. The hash
drives a separate view whose data comes from its OWN endpoint, and that endpoint is the
real prize for Binance Agent ID ecosystem plays:

```
GET https://whalecalls.club/launchpad-data
```

`source` = **`币安 AI 项目监控 · BSC`** (Binance AI Project Monitor · BSC), `chainId 56`,
no auth. This is a curated live mint monitor of the Binance Agent ID ecosystem — the
feed the user means by "filter binance agent id".

## Mode behavior

| Query | Returns | Use |
|-------|---------|-----|
| (no params) | 3 rows — currently hot | live pulse, cheap |
| `?mode=history&threshold=N` | 30 rows — curated recent plays | main poll; `N` = alert threshold, `total` scales with it (1→~164k, 2→~70k, 5→~24.7k) |
| `?mode=live` | 4 rows | live status |
| `?mode=hot` | 0 | no such concept — ignore |

## Row fields (all usable)

- `mint` — mint contract CA (the audit target); `token` — token CA; `chainId: 56`
- `name`, `play` — 代币铸造 (token mint) / NFT 铸造 / 付费参与 (paid) / shares
- `agents` — total distinct Agent IDs; `burst` — new agents in 3 min; `alerts1h`/`alerts12h`
- `stage` — live on-chain progress: `kind`, `amount`, `cap`, `percent`, `price`,
  `payment` ("0 BNB" = free), `paymentTx`, `block`, `updated`, `timing.firstObserved`
- `website` / `x` — project links (feed straight into the social gate)
- `status`, `qualification`, `at`, `heatAt`, `open`, `left`, `fee`

## Integration (poll → audit → mint)

> Already wired end-to-end: `~/.hermes/scripts/bia_launch/bia_launch_poller.py` polls both the
> hot + history modes, dedupes by `mint` (`state.json`), and writes `bia_feed.json` (metadata)
> + `bia_contracts.json` (CA list for `audit_batch.py`). `candidate_discovery.py` runs it and
> merges BIA rows into the same candidate stream that `mint_audit_pipeline.py` audits, and
> `mint_audit_pipeline.py`'s `load_names()` reads `bia_feed.json` for name/website/X. Do NOT
> rebuild this — extend the poller if the feed changes. A run that discovers nothing new must
> stay hash-stable (the monitor gate fires the agent only on change).

1. Poll `GET /launchpad-data` (default for hot 3, `?mode=history&threshold=1` for the 30
   recent). Small payload, no pagination — diff by `mint` against a persisted seen-set.
2. `mint` → candidates into `audit_batch.py` (same path as X-watcher/wallet candidates).
3. `agents`/`burst`/`alerts1h` = **play-heat score** (Agent ID convergence) — add as a
   report field. `stage.percent/cap/price/payment` gives mint progress and free-vs-paid
   without probing getters yourself.
4. `website`/`x` → social validation as usual.

## BIA-specific caveats

- **`evidence` field is collector-annotated, NOT verified** (`"采集端玩法标注，未独立核实"`).
  The `play` label is the collector's guess. ALWAYS run your own on-chain audit + social
  gate; never mint on the feed's label alone.
- **Free-vs-paid must be derived from BOTH `stage.price` AND `stage.payment`.** Some
  rows carry a real `price` (e.g. `0.002 BNB`) with an empty `payment` field — reading
  only `payment` misclassifies a paid mint as gas-only. Treat a row as gas-only only
  when both are `0`/empty; otherwise surface the actual price and let the audit's
  `mint()` value=0 simulation be the final word.
- **Cross-check sanity:** the top row when polled was `Agentic Coin` mint
  `0x6288dfe8…3743` = the exact AGC/agcc.fun minter (`claimFree`/`mintPool`) already in
  the AGC watch. A matching known minter confirms the feed is current and real; use it
  as a liveness check.
- This feed is a STRICTLY better source for agent-ID plays than the generic `/api/state`
  (`y_anomaly` is mostly memecoin narrative-borrow). Prefer `/launchpad-data` when the
  user asks for "binance agent id play".
