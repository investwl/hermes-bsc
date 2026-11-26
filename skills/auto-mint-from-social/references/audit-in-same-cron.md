# Audit-in-same-cron pipeline (smart-wallet-tracker)

The user's standing requirement: when a free-mint candidate appears, the audit runs IN THE SAME
cron job — not deferred to the agent that fires on change. The monitor script itself produces the
final report; the agent only formats/delivers it.

## Pipeline shape (unified_mint_monitor.sh)

```bash
# 1. tracker.py — smart-wallet nonce diffing, emits transfer JSON lines
# 2. candidate_discovery.py | mint_audit_pipeline.py  # ONE pass, piped
```

**Run discovery and audit in ONE pipeline pass.** `candidate_discovery.py` persists its own state
file, so running it twice in one tick yields 0 candidates the second time and the audit silently
gets nothing. Pipe its stdout straight into the audit pipeline.

## mint_audit_pipeline.py contract

- Reads candidate JSON lines from **stdin** (already state-deduped by discovery).
- Per candidate: `audit_batch.py` (on-chain) → web validation via **DuckDuckGo HTML** (no API key:
  `https://html.duckduckgo.com/html/?q=…`, parse `result__a` anchors, follow `uddg=` redirect
  param) → project name/creator from `unitytool_launches.json` / `agentidhub_projects.json`.
- Cap **MAX_PER_RUN = 5** — a serial audit of 20+ contracts + 2 web searches each exceeds the
  15-min cron window and times out.
- Report is **deterministic** (no timestamp in the body) so the monitor's hash-gate stays stable
  when nothing is new; no candidates → empty stdout → hash unchanged → agent not fired.

## Required report fields (per candidate)

```
- Nama proyek + contract 0x…
  - ⚠ MINT CUSTOM TERDETEKSI: <sig> → selector di luar set standar; jangan buang, deep-dive
    entrypoint aslinya (bisa saja free/gas-only).   # ONLY when payable_mints non-empty
  - Alasan berpotensi (score N, VERDICT): <audit notes>
  - Sumber penemuan: unitytool|agentidhub|bia (creator/wallet .ai mint duluan: 0x…)
  - Website: yes/no — <URL kalau ada>
  - Akun X: yes/no
```

`source` + `discovered_by` come from the discovery metadata; website/X from the DuckDuckGo search.
Project-name queries use `<name> crypto project website` and `<name> twitter X account`.

**`payable_mints` / the custom-mint line is a deep-dive trigger, not a verdict.** The pipeline passes
`audit_batch.py`'s `payable_mints` field through to the report. When the fixed 4-selector probes miss a
custom payable mint, audit_batch downgrades the penalty to `-10` (deep-dive flag) instead of `-40`, so
such a candidate scores low and lands in AVOID — but it is precisely the BOBBIE shape (a good gas-only
mint behind a non-standard entrypoint). The report line exists so the agent investigates the real
entrypoint instead of discarding the candidate on the heuristic score. AVOID-from-low-score + a
non-empty `payable_mints` = run the custom-mint resolution in the SKILL.md pitfalls, never a silent skip.

## Adding a new candidate source (the pattern)

Every source is one poller/scraper that writes a metadata file keyed by mint, plus three small
hooks. Keep them state-deduped and deterministic so the monitor hash stays stable when nothing
is new.

1. **Poller** (`scripts/<name>_poller.py`): fetch → normalize → dedupe by mint address against
   `state.json`. Emit JSON lines; also write a machine-readable feed (`<name>_feed.json`, a dict
   `{mint: {name, website, x, ...}}`) and a flat list (`<name>_contracts.json`) for audit_batch.
   Sort output (heat desc, then mint) so the hash is reproducible.
2. **`candidate_discovery.py`**: add `extract_<name>()` reading the feed, `run_<name>()` invoking
   the poller in `main()`, and merge into the shared `candidates` dict + `candidate_state.json`.
   `first_run` seeds the baseline and emits nothing (same as the other sources).
3. **`mint_audit_pipeline.py` → `load_names()`**: read the same feed so the report shows the
   project name / website / X for that source (the pipeline maps `source → metadata file`).

Run discovery once manually after wiring a source to seed `candidate_state.json`; otherwise the
next cron tick floods with the whole new catalog at once.

## BIA-AI source (whalecalls.club launchpad-data)

`scripts/bia_launch/bia_launch_poller.py` polls **`GET https://whalecalls.club/launchpad-data`**
(no auth) — the Binance AI Project Monitor · BSC feed: real mint contracts (`chainId 56`) being
driven by Binance Agent ID wallets, with `agents` (distinct), `burst` (3-min), `alerts1h/12h`,
`play`, `status`, and on-chain `stage` (kind/percent/amount/cap/price/payment/firstObserved).
Modes: default = currently-hot (~3); `?mode=history&threshold=1` = 30 recent; `?mode=live`.

- Treat `stage.price`/`stage.payment` as an annotation only — compute `gas_only_likely` from BOTH
  being 0/empty; the mint simulation in audit_batch is the real gas-only verdict.
- `evidence` reads "collector-annotated, not independently verified" — never trust the `play`
  label; audit_batch decides.
- The BIA feed is the Agent-ID-native source and usually fresher than unitytool/agentidhub, but
  its contracts still overwhelmingly fail the strict gate (see below).

## Finding new open data sources (SPA reverse-engineering)

Most of these dashboards are JS SPAs whose data lives on a JSON API behind the same origin —
often readable without login. To find the endpoints:

1. `curl -sL <page>` → note the `<script src>` bundle(s).
2. `curl` each bundle and grep for `fetch("` / `"/api/…"` / `"/<name>-data` — the path list is the
   API surface. Test each with `curl -H "Accept: application/json"`.
3. Workspace/insights endpoints usually return `{"error":"Login required"}`; state/history/rankings/
   launchpad endpoints are typically open.

A `?stream=1` (or `delta=1` + stream) variant is SSE and **hangs under curl** — it never closes,
so a foreground `terminal` call times out. Poll the plain endpoint and diff by record `id`/address
yourself; do not rely on the stream/delta flag for polling.

## Pitfalls

- **`audit_batch.py`'s internal social gate fails when the pipeline calls it** — the pipeline
  invokes it with only `{"contract": a}` (no `text`/`urls`), so its own social check sees nothing,
  zeroes the score, and notes "social validation failed". The pipeline's separate website/X check
  is what actually surfaces socials (it may report `Website: yes`). Read the audit_batch score as
  the conservative gate, not as proof socials are absent. To make audit_batch's social gate pass
  on purpose, pass a dict with `text` (containing `@handle`) and `urls` ([website]) — x.com URLs
  alone are skipped as platform domains; the handle must appear as `@handle` in `text`.
- **Sourcify `exact_match` is the hard bar.** Fresh launchpad/Agent-ID contracts routinely verify
  only as `match`/`partial` or not at all → -100 → AVOID, regardless of a clean on-chain surface.
  Expect a low PASS rate on these sources; that is the gate working, not a broken probe.