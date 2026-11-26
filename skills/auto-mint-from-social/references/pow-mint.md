# Proof-of-work NFT mints (nonce brute-force)

Some gas-only free mints (Agent-ID gated, e.g. PawGang/GLOOP-style) require the caller to find a
nonce such that `keccak256(abi.encodePacked(minter, nonce))` has at least `difficultyBits()` leading
zero bits, then call `mint(nonce)`. `difficultyBits()` is often a **phase ladder**: a pure function
of totalMinted (e.g. 24 bits < 834 mints, 27 < 1670, 30 < 2504, 33 thereafter). The PoW is the only
cost besides gas — the mint is still gas-only free (value 0), so the audit waiver applies.

## Message layout — the nonce offset pitfall

`abi.encodePacked(address, uint256 nonce)` is **20 + 32 = 52 bytes**. The 32-byte nonce spans bytes
20..51, big-endian. For a 64-bit brute-force counter, only the LAST 8 bytes (offsets **44..51**) are
nonzero; bytes 20..43 are zero.

- **Correct:** write the 8-byte counter at `block[44+i]` for i=0..7 (MSB at 44, LSB at 51).
- **WRONG (cost an hour):** writing it at `block[20+i]` (offsets 20..27) silently shifts the nonce 24
  bytes early. The digest is wrong for every nonce != 0, and it only *matches by coincidence* when
  nonce == 0 — so a `keccak(addr||0)` self-test passes while all nonzero solutions are bogus.

Always verify the solver against a reference hash before a long run: compute `keccak256(addr||nonce)`
in BOTH your solver and a trusted lib (`Crypto.Hash.keccak` via `python3.12`, or `eth_utils.keccak`)
for the same nonce and compare bytes, not just the zero-bit check.

## C solver (fast)

Python (`pycryptodome` ~180k/s) is far too slow for 27+ bits (~2^27 avg attempts). Compile a minimal
keccak-f C program with `gcc -O3 -march=native -fopenmp`. For a 52-byte message the whole hash is ONE
rate block (rate 136 for keccak-256): absorb the 52 bytes + `0x01` pad + `0x80` at byte 135, run one
keccak-f, read the first 32 bytes. Check `top bits zero` as `digest[0..full-1]==0` and
`digest[full] & (0xFF<<(8-rem)) == 0`. ~1M/s/core; 30 bits ≈ 15 min on 2 cores.

Run it in the background (terminal `background=true`, `persist_on_release=true`) and let a 1-minute
cron coordinator drive it; do not block the turn on a 15-minute solve.

## Adaptive difficulty — re-validate before broadcasting

The difficulty at mint time is `difficultyBits()` read from the CURRENT `totalMinted`. If supply
crosses a phase boundary (e.g. 2504 mints) between when you solved a 30-bit nonce and when you
broadcast, the contract's new 33-bit check rejects it as `proof too weak` — the old nonce is dead.

- Before broadcasting, recompute `keccak256(addr||nonce)` and check it against the CURRENT
  `difficultyBits()`; if it no longer clears, re-solve at the new difficulty.
- The coordinator should, each tick: read `totalMinted`+`difficultyBits()`; if the phase changed and
the running solver targets the old difficulty, kill it and restart for the new one.

## Non-payable mint = gas-only confirmation

A `function mint(...)` with NO `payable` keyword in the verified source proves value must be 0 — the
solidity compiler reverts on any nonzero `msg.value`. That is direct in-source confirmation that the
mint is gas-only free, independent of any `price`/`quote` getter.

## Source + state getters (PawGang example)

Pull the verified source with Sourcify v2 `?fields=sources` (`sources.<file>.content`) and grep the
`onlyOwner` functions to enumerate privilege surface; a contract whose only `onlyOwner` fns are
`setBaseURI`/`lockBaseURI` and NO `withdraw`/`pause`/`setDifficulty` is clean for a free mint.
Selectors to read state (`agent.json` usually lists them): `totalMinted()` `0xa2309ff8`,
`difficultyBits()` `0x249379ad`, `mintOpen()` `0x24bbd049`, `hasMinted(address)` `0x38e21cce`,
`mint(uint256)` `0xa0712d68`. Also read `hasMinted(wallet)`, registry `balanceOf(wallet)` (Agent ID
gate), and the contract's BNB balance (`0` = nothing to withdraw).

## Coordinator pattern (1-minute cron)

A `no_agent` cron (`schedule: 'every 1m'`, `script: <coordinator>.py` under `~/.hermes/scripts/`)
drives the mint: each tick read state; if no valid nonce for the CURRENT difficulty and no solver
running, restart the solver; if a valid nonce exists, `baw contract-call preview` value 0 then
`execute` when BAW is authed. Keep the script quiet on routine ticks (empty stdout = no spam).
