# Backend-voucher free mint (mintFree + off-chain signature)

Some free mints are NOT permissionless: `mintFree(uint256 expiry, bytes signature)` is `nonpayable`
but reverts unless `signature` was produced by the project's backend (a `signer` immutable + often a
`registry.balanceOf(wallet)` Agent-ID gate). You cannot mint without an off-chain voucher. This is the
flow — find the endpoint, fetch the voucher, verify it on-chain, then execute. It is NOT time-critical
(the mint is already open), so the fastmint timed-trigger machinery is not needed; the shared part is
the `baw contract-call preview` → `execute` step.

The audit DECISION that lets you fire (gas-only waiver, gates, score) lives in `bsc-contract-audit`;
this file only covers turning a clean decision into a broadcast.

## 1. Locate the backend + endpoint

- The backend URL usually lives in the site's `agent.json` (`contracts.nft`, `contracts.registry`,
  `contracts.marketplace`) or a script reference — NOT in the inline page JS, which often only polls
  the RPC for a minted counter. `grep -i backend <site>/agent.json`.
- The mint route is discovered by probing, not by guessing once. A `POST <backend>/mint-pass` with a
  wrong/empty body returns a **400 that names the missing field** — e.g.
  `{"ok":false,"error":"phase must be 0 (free) or 1 (public)"}`. That error is the clue: send
  `{"phase":0,"address":"0xWALLET"}` (or `wallet`).
- Route names to try in order: `mint-pass`, `mint`, `sign`, `voucher`, `free-mint`, `pass`, plus
  `v1/`-prefixed variants. `GET` probes mostly 404; the endpoint is a `POST`.

## 2. Fetch + verify the voucher BEFORE spending gas

```bash
curl -s -X POST "https://<backend>/mint-pass" -H "Content-Type: application/json" \
  -d '{"phase":0,"address":"0xWALLET"}'
# -> {"ok":true,"minter":"0xWALLET","phase":0,"expiry":<uint256>,"signature":"0x<65B>","nft":"0xNFT"}
```

Check `expiry > now` and `hasFreeMinted(wallet) == false`, then **verify the signature by simulating
the actual call** — the authoritative check, better than manual ECDSA recovery:

```bash
# calldata = selector(mintFree(uint256,bytes)) + expiry + bytes offset 0x40 + len + sig data (pad to 32B)
# eth_call value 0, gas 300000, from the wallet
curl -s -X POST "$RPC" -H 'Content-Type: application/json' -d '{"jsonrpc":"2.0","id":1,
  "method":"eth_call","params":[{"from":"0xWALLET","to":"0xNFT","data":"$CAL","gas":"0x493e0"},"latest"]}'
# result "0x" (no revert) = signature recovers to the signer AND the free path works.
# eth_estimateGas then gives the real gas cost.
```

`eth_call` success is the signal the `baw contract-call preview` will accept. The preview's
`balanceChanges` shows the tokenId it will mint, but the id can shift by one between preview and
execution if another minter lands in between — confirm `ownerOf` after the tx, don't assume the
previewed id.

## 3. Execute (gas-only) and confirm

```bash
baw contract-call preview --binanceChainId 56 --from 0xWALLET --to 0xNFT --value 0 --inputData "$CAL" --json
baw contract-call execute --requestId <preview_requestId> --json   # -> BROADCASTED + txHash
# poll eth_getTransactionReceipt; status 0x1 = mined. Then read tokenMineral/tokenGrade/ownerOf on
# the actual id, and re-check the free counter + remaining pool.
```

After a mint, the `Minted` log's non-indexed data may look like ONE word even when the event declares
three non-indexed fields — do not parse the log to get mineral/grade; read the getters
(`tokenMineral(id)`, `tokenGrade(id)`) directly.

## Pitfalls

- **The signature is the BACKEND's, not the wallet's.** The wallet only signs the tx via BAW (value 0,
  gas only) — the mint is still gas-only for the wallet even though `mintFree` takes a signature. Do
  not treat the presence of a signature argument as a paid/approval action.
- **The eth_call pre-simulation is the real gate.** A `baw preview` that succeeds but a manual
  `eth_call` that reverts (or vice-versa) — trust the direct `eth_call` with explicit gas from the
  user's wallet (the backend re-derives gas/tx.origin, same as the audit skill's note).
- **No confirmation pause on a verified gas-only free mint.** Per the user's standing rule, once the
  audit is clean (gas-only, no hard-block) and the voucher verifies, execute immediately.

## Reference instances

- **Agentite** (verified 2026-11): NFT `0xa587f3ef2bec919255fcfff36a6bdd82cf4d87e2`; backend
  `https://agentite-backend.agentitegems.workers.dev`, route `POST /mint-pass`, body
  `{"phase":0,"address":"0xWALLET"}` → `{minter, phase, expiry, signature, nft}`;
  `mintFree(uint256,bytes)` selector `0xc355cc21`; registry (Agent ID)
  `0x60B9262456dE011F7d15a54CdD8c48bAaa8B022F`.
