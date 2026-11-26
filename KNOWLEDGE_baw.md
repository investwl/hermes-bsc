# BAW-related operational knowledge (moved out of live memory 2026-11-27)

## Auto-mint on audit PASS
Once a gas-only free-mint audit passes (>=85, no binding cap) OR is verified gas-only-free
with no hard-block flags, EXECUTE the mint immediately — no confirmation pause. Gas-only free
only (value 0, no payment/approval/signature). Origin: 2026-11-08 the user missed the Oddlode
free mint (sold out) because the agent paused for confirmation; user forbade pausing again.

## Automation scope
Automation is allowed up to audit/simulation, but mint/execute only with explicit user
confirmation; mints are gas-only (no payment, approval, or signature).

## BNB -> USD inline conversion
Whenever a reply states an amount in BNB (mint price, gas, balance, cost, deposit), convert
to USD inline AT that spot using the live BNB/USD rate fetched at reply time — never a stale
rate. The $ figure sits next to each BNB number, not as a footer.

## Failure / stall handling
When something fails or stalls, re-explain in plain language: what it is, is it dangerous,
what is lost — not technical jargon.

## Wallet tracker (was memory item 2)
~/.hermes/scripts/wallet_tracker/{tracker.py,pricing.py}; cron smart-wallet-tracker 60m via
unified_mint_monitor.sh. ~618 wallets (519 JAGENT + unitytool leaderboard /api/wallets/top).
Free-mint: unitytool /api/launches + agentidhub project-catalog.js. Audit audit_batch.py;
refresh 8h update_wallet_list.sh. Nodereal key ~/.hermes/config/nodereal.json.

## Agent ID (was memory item 3)
User BSC .ai Agent ID handle 'yvohvn' (registry 0x60B9...22f) -> eligible agent-gated free mints (OSK etc).
