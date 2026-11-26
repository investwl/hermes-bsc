# Marketplace listing read (on-chain, no browser/API key)

Read the active listings of a BSC NFT market contract directly from the chain, and price a held
token against its peers. Needs only the market contract address + an RPC — no Element/OpenSea key,
no browser. Use when the user asks "at what price are people listing / what's the floor / how much
is my NFT worth".

## Steps

1. Get the market contract address. It usually lives in the site's `agent.json`
   (`contracts.marketplace`) or in the site JS; the NFT site often pins all three contracts
   (nft / registry / marketplace) in one `agent.json`.
2. Read `totalMinted()` (or `totalSupply`) on the NFT contract — the id range to scan is
   `0..totalMinted-1`.
3. For each id, `eth_call` `getListing(uint256)`. It returns **`(address seller, uint256 price)`**
   = word0 seller, word1 price. `word0 == 0` (full 64-hex word) = no listing; skip it.
4. Collect the priced listings, sort, and report floor / max / the price histogram (most listings
   usually cluster at one round number near the floor).

## Pitfalls

- **Zero-address check must compare the FULL 64-hex word.** An ABI-encoded address is padded to 32
  bytes = 64 hex chars. A check written as `seller == "0x" + "0"*40` (20-byte shape) NEVER matches a
  64-hex word, so every non-listed token reads as listed (844 "listings" from 22 real ones). Compare
  `word0 == "0"*64` instead, or decode the last 40 hex of the word and compare that to `"0"*40`.
- **A listing with a non-zero price but a zero seller is a decode error, not a state.** `getListing`
  returns `(seller, price)` in that order — seller is word0. Reading them in reverse is the classic
  cause.
- **Asking price ≠ realized price.** Listings can be open while `buy` is gated (e.g. `tradingOpen()`
  flips only once `totalMinted()` reaches a threshold). Until buying unlocks, the floor is an ask
  only — say so, don't report it as a sale price.
- **Listings don't auto-expire** unless the contract says `listingsExpire`; a cancel sets both seller
  and price to zero. Don't assume a priced listing is stale just because it is old.
- **Read `getListing` by id, not by index** — `getListing(uint256)` is keyed on tokenId, and there is
  usually no `tokenOfOwnerByIndex`-style enumerator on the market.

## Pricing the token

- Read `tokenMineral(id)` / `tokenGrade(id)` (or the collection's trait getters) for the floor
  listing AND for your token. Price your token in the same cluster: most Common-grade stones in the
  Agentite example list at the floor cluster (0.0003 BNB); a rarer grade/mineral asks higher.
- After any mint, confirm the actual tokenId on-chain (`ownerOf`) before pricing — a preview may
  predict one id but a race with another minter shifts it by one.

## Agentite reference (verified 2026-11)

- NFT `0xa587f3ef2bec919255fcfff36a6bdd82cf4d87e2` · marketplace `0x0910182F40D3B60f2577De79aBdecf7915178cEF`.
- `getListing` decode: word0 seller, word1 price. Floor ~0.00027 BNB, most listings 0.0003 BNB,
  max 0.0041 BNB, all Common grade. Buying locked until 1,500 minted.
