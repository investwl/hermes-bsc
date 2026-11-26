# Agent-ID NFT launch template (BSC) — fingerprint & free-lane semantics

A recurring byte-identical contract family on BSC (seen: Lumigeisha LUMI, Elybirds,
Fangcount FANGCT, Zapcourier VOLTVX). solc 0.8.24, ~2000 lines, Sourcify `exact_match`.
Recognize it and reuse this probe set instead of re-deriving each collection's interface.

## Fingerprint
- `AGENT_ID = IAgentIdRegistry(0x60B9262456dE011F7d15a54CdD8c48bAaa8B022F)` — same registry across
  the family; `handleOf(wallet)` must return a non-empty string to mint (`NoAgentId`).
- ERC-721 + ERC2981 + Ownable; constructor `_setDefaultRoyalty(initialOwner, 500)` = **5%** to owner.
- Constants: `MAX_SUPPLY`, `FREE_SUPPLY`, `FREE_PER_WALLET = 1`, `MAX_PER_WALLET = 50`,
  `PRICE = 0.00005 ether`. Name/symbol/`MAX_SUPPLY`/`FREE_SUPPLY` differ per collection; logic identical.
- State: `totalSupply`, `freeClaimed`, `mintOpen`, `mintedBy(address)`, `freeUsed(address)`.
- `mint(uint256 qty) payable`: `msg.sender == tx.origin` (`OnlyWallets`), `mintOpen`, `qty>0`,
  `totalSupply+qty <= MAX_SUPPLY` (`SoldOut`), `mintedBy+qty <= MAX_PER_WALLET`,
  Agent ID handle present, `msg.value == (qty - freeFor(msg.sender,qty)) * PRICE` (`WrongPayment`).
  Emits `Launched(to, tokenId, agent)` per token.
- Art fully **on-chain**: `tokenURI(id)` = base64 `data:application/json` URI with inline SVG image;
  `image(id)` returns the SVG; **no `baseURI`** getter (frozen).
- Owner-only: `setMintOpen`, `setRoyalty`, `withdraw()` (contract balance → `owner()`), no `setBaseURI`.

## Free-lane semantics (the decisive part)
```
freeFor(wallet,qty) = min( FREE_PER_WALLET - freeUsed[wallet],  FREE_SUPPLY - freeClaimed,  qty )
quote(wallet,qty)   = (qty - freeFor(wallet,qty)) * PRICE
```
"First mint free" is **not a per-wallet right** — it is the min of a per-wallet allowance AND a
shared global pool (`FREE_SUPPLY`). When `freeClaimed == FREE_SUPPLY` the pool is gone for EVERYONE:
`freeFor(wallet,1) = 0`, `quote(wallet,1) = PRICE` (paid), `mint(1)` value 0 reverts `WrongPayment`.

## Canonical probe set (all `rpc.py call`; `0xWALLET` = the user's wallet)
```bash
python3 scripts/rpc.py call $ADDR "freeFor(address,uint256)(uint256)" 0xWALLET 1   # 0 = no free left
python3 scripts/rpc.py call $ADDR "quote(address,uint256)(uint256)" 0xWALLET 1    # 0 = free, >0 = paid
python3 scripts/rpc.py call $ADDR "FREE_SUPPLY()(uint256)"
python3 scripts/rpc.py call $ADDR "freeClaimed()(uint256)"      # == FREE_SUPPLY => pool exhausted
python3 scripts/rpc.py call $ADDR "mintedBy(address)(uint256)" 0xWALLET            # mint counter
python3 scripts/rpc.py call $ADDR "owner()(address)"
python3 scripts/rpc.py call $ADDR "totalSupply()(uint256)"  + "MAX_SUPPLY()(uint256)"
python3 scripts/rpc.py call $ADDR "mint(uint256)" 1 --raw      # value 0 + gas 300000; 0x = free path live
python3 scripts/rpc.py call 0x60B9262456dE011F7d15a54CdD8c48bAaa8B022F "handleOf(address)(string)" 0xWALLET
```
`freeFor(wallet,1)`/`quote(wallet,1)` are the ONE-call answers: read them before trusting any
"first mint free" banner. A deep dive that finds `freeClaimed == FREE_SUPPLY` means there is NO
gas-only path — only a paid 0.00005 BNB mint (surface as headline, ahead of score/website/X blockers).

## Mint counter vs holding
`mintedBy(wallet)` (selector `0x3cef28d2`) is the authoritative mint counter for this family. A
wallet can have `balanceOf(wallet) > 0` while `mintedBy(wallet) == 0` — holding via transfer, not a
mint. Cross-check both before concluding "smart wallet minted".

## Observed outcomes
- **Lumigeisha LUMI** `0x11aba96f117b396a0efcc919fa54ffcc8319e64d`: `MAX_SUPPLY 2272`, `FREE_SUPPLY 1817`;
  free path verified (`mint(1)` value 0 succeeds) but AVOID on transparency (no X/website); 0 of 905
  tracked smart wallets minted (`mintedBy` 0 all).
- **Elybirds** `0x43621df3f0a215f507ebbe5ecf530714788bf29f`: free first mint, minted (tokenId 7212).
- **Fangcount FANGCT** `0x75a2d4f6f158240cb5fd4b4f866cea85b143d165`: `MAX_SUPPLY 1083`, `FREE_SUPPLY 866`,
  `freeClaimed 866/866` = **pool exhausted** → no free path, paid 0.00005 BNB; owner `0xd76d5918...`
  (serial deployer, same as Lumigeisha); 12 smart wallets hold 1 token, `mintedBy` 0 (via transfer).
- **Zapcourier VOLTVX** `0x672c1df4f7121dacbd3504995441c47d2fabcddc`: `MAX_SUPPLY 890`, `FREE_SUPPLY 712`,
  `freeClaimed 712/712` = pool exhausted; owner `0xa0542755...` (different).
