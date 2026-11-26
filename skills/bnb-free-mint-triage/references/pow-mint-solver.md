# Proof-of-work mint solver (keccak256(address || nonce))

PoW-gated free mints (PawGang, GLOOP, Agentic Pixels style) require a `nonce` such that the
contract's PoW check passes — typically the top `difficultyBits()` leading bits of
`keccak256(abi.encodePacked(msg.sender, nonce))` are zero. The solve is OFF-chain; the contract
only verifies. `mint(nonce)` is usually `non-payable` (value 0 = gas-only free), so it fits the
gas-only policy.

## The encoding (the bug that costs hours)

`abi.encodePacked(address, uint256 nonce)` = **20-byte address + 32-byte uint256**. For a 64-bit
nonce the 8 meaningful bytes sit at message offset **44–51** (the LAST 8 bytes of the 32-byte
uint256, big-endian). Writing them at offset 20–27 (right after the address) silently computes
`keccak256(addr || (nonce<<192))` — it passes only for nonce=0 and is wrong for everything else,
and every solution it "finds" reverts `proof too weak` on-chain. Symptom: a solver that finds
nonces the reference keccak disagrees with (verify against `Crypto.Hash.keccak` before trusting it).

```c
// inside the per-nonce setup, after memcpy(block, addr, 20):
for (int i = 0; i < 8; i++) block[44 + i] = (nonce >> (56 - 8*i)) & 0xff;  // offset 44, NOT 20
block[52] = 0x01;   // keccak pad byte
block[135] = 0x80;  // rate=136 -> last byte of the single rate block
```

The top-`bits` check: `full = bits/8; rem = bits%8`; all `out[0..full-1] == 0` AND
`(out[full] & (0xFF << (8-rem))) == 0`. (Contract does `uint256(digest) >> (256-bits) == 0`.)

## Reference keccak (verify, never trust the first run)

Python 3.12 pycryptodome (`Crypto.Hash.keccak`) is the reference — NOT `hashlib.sha3_256` (FIPS
SHA3 pads differently). Compile the C solver, find an easy `bits=8` solution, and confirm the same
nonce gives `digest[0] == 0` in pycryptodome before burning an hour on 30+ bits:

```bash
python3.12 -c "from Crypto.Hash import keccak; w=bytes.fromhex('<wallet>'); \
  k=keccak.new(digest_bits=256); k.update(w+<nonce>.to_bytes(32,'big')); \
  print('top8zero:', k.digest()[0]==0)"
```

**A background solver that produces nothing after ~1 h is a red flag even when the binary was
verified.** Kill it, run a short foreground `bits=8` sanity (must print a nonce whose
pycryptodome digest is top-byte zero), then relaunch — a long silent run usually means the
launched process is the wrong/old binary or a broken wrapper, not that the puzzle is unusually
hard at the current bits.

## Speed (scalar C, ~1M/s per 2 cores)

Compile `gcc -O3 -march=native -fopenmp`. A 52-byte message fits ONE keccak-f rate block (136 B),
so each hash is one permutation. `2^bits` expected iterations:
- 24 bits ≈ 16s · 27 bits ≈ 2 min · 30 bits ≈ 15 min · 33 bits ≈ 2.3 h.

Do NOT over-optimize the lane setup: precomputing the fixed lanes and re-copying 25 u64 (200 B)
per call was SLOWER than the plain `memset(block,0,136)+memcpy(addr,20)` + keccak-f. `keccak-f`
dominates; leave the block setup simple.

## Difficulty phases are a moving target

`difficultyBits()` is usually a PURE function of `totalMinted` (e.g. PawGang: 24 bits 0–833, 27
at 834, 30 at 1670, 33 at 2504). A solver started for 30 bits is WASTED the moment `totalMinted`
crosses into the 33-bit phase — its nonce reverts `proof too weak`. A coordinator cron MUST detect
a difficulty change and kill/restart the solver for the new bits, not just start one if none is
running (the naive "start if no solver alive" check leaves a dead 30-bit solver grinding while the
contract needs 33 bits).

Watch the supply rate too: at the hardest phase the mint rate collapses (every agent grinds the
same PoW), so supply stalls — that is the window in which a slow 33-bit solve can still win. But a
slow solve vs a fast-selling supply is usually a loss; report the odds, don't promise.

## Coordination pattern

- Solver writes the nonce to `/tmp/pawg_nonce_<bits>.txt` when found; the cron re-validates it for
the CURRENT `difficultyBits()` (recompute the top-bits) before using it, because the difficulty
may have moved after the solve.
- One-shot cron every 1 min: read `totalMinted`/`difficultyBits`/`hasMinted(wallet)` → if
`hasMinted` or `sold out` stop; if a valid nonce for the current bits exists AND BAW is authed,
`baw contract-call preview` (value 0) then `execute` reusing the `requestId`; else ensure a solver
for the current bits is running (restart if its bits != current).
- `baw wallet agent-id --json` (`claimed:true`) is the auth probe; a fresh session needs the QR
sign-in + user app approval. devMode must be `enabled:true` for `contract-call preview`.
