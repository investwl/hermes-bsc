# claimFree position indices

`claimFree(uint256[] ids)` on the AGC mint contract claims specific FREE positions. The
index is a 0-based position id in the caller's `freePos[msg.sender]` array, NOT a token id
or a share count.

## Source of truth (verified contract)

The verified source is cached at `~/.hermes/scripts/x_watch_phkaa/agc_src.json` →
`sources['src/AGCMinter.sol']['content']`. Core logic:

```solidity
if (ids.length > MAX_BATCH) revert TooMany();
FreePos[] storage list = freePos[msg.sender];
uint256 n = list.length;
...
} else {
    for (uint256 k; k < ids.length; ++k) {
        uint256 id = ids[k];
        if (id >= n) revert BadPosition();          // out-of-range -> REVERT
        FreePos storage p = list[id];
        if (p.claimed || block.timestamp < uint256(p.time) + REFUND_DELAY) continue;  // skip
        p.claimed = true;
        sharesSum += p.shares; agcSum += p.agc;
        done[count++] = id;
    }
}
if (count == 0) return;   // all skipped -> no-op, no revert
```

## The three outcomes for a given index

| Outcome | Behaviour | On-chain signature |
|---|---|---|
| `id >= n` (no such position) | `revert BadPosition()` | revert, but NodeReal strips it to `execution reverted: 0x` (empty data) |
| position claimed or immature | `continue` | NO revert, silent no-op (count stays 0 → return) |
| valid & mature | claims it | returns `0x` from `eth_call`, refund + AGC on tx |

**Pitfall:** NodeReal returns `BadPosition` as empty revert data (`0x`), so you cannot
distinguish "index doesn't exist" from a bare revert by the data alone. `pending(wallet)`
gives the TOTAL free BNB+AGC but not which index holds it. The only reliable way to find
the valid index is to probe.

## Probe recipe (find the valid index)

`eth_call` each candidate index on NodeReal with explicit gas, from the wallet:

```bash
python3.12 -c '
import json, urllib.request
from Crypto.Hash import keccak
RPC="https://bsc-mainnet.nodereal.io/v1/<key>"
W="0x1b8cdB9e482f64D016A9DD8cCE82B8258681bB8b"; M="0x6288DFe86f22B53eEB6886aE2D78941de7483743"
def rpc(m,p):
    b=json.dumps({"jsonrpc":"2.0","id":1,"method":m,"params":p}).encode()
    r=urllib.request.Request(RPC,b,{"Content-Type":"application/json"})
    return json.load(urllib.request.urlopen(r,timeout=30)).get("result")
def enc(ids):
    return "0x73fc9ccc"+"0"*62+"40"+"0"*63+str(len(ids))+"".join("0"*63+str(i) for i in ids)
for ids in ([0],[1],[2],[3],[4]):
    print(ids, "->", rpc("eth_call",[{"from":W,"to":M,"data":enc(ids),"gas":"0x2dc6c0"},"latest"]) or "REVERT")
'
```

The index that returns `0x` is the one that will claim. Typical case: one mint → one position
at index `0`.

## Divergence gate

If the user names a specific index (e.g. `claimFree([2])`) and it reverts while `[0]`
succeeds, do NOT broadcast the user's index. Surface it: "index 2 doesn't exist; only index 0
is claimable (N shares → BNB refund + AGC)", show the valid preview, and get explicit
confirmation before executing the different index.
