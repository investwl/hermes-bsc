---
name: nft-followup
description: Use when checking held NFTs for follow-up actions (claim/burn/stake/hatch/mint again) and value.
---

# nft-followup

Cek **satu per satu** NFT yang dipegang wallet: apakah masih ada **kelanjutan** yang
bisa dilakukan (claim reward, burn, stake/unstake, hatch egg, mint lagi — gratis
atau berbayar), dan **value** tiap NFT. Read-only: tidak pernah mint/claim/burn/stake.

## FAST PATH (default)

```bash
python3.12 ~/.hermes/skills/nft-followup/scripts/nft_check.py
```

- Satu tool call, output siap salin. Tanpa analisis tambahan.
- Script: temukan kontrak NFT dari tx history (`decimals==0` receive), cek balance
  on-chain, fetch ABI Sourcify (cache 24 jam di `state/abis.json`), probe view
  functions via JSON-RPC batch, klasifikasi aksi lanjutan, lalu value.
- **Klasifikasi aksi yang dideteksi:**
  - `⚠️ REWARD_CLAIMABLE` — ada reward/pending token yang bisa di-claim.
  - `🎁 FREE_MINT_AVAILABLE` — kuota mint gratis masih tersisa (price 0).
  - `💰 PAID_MINT_AVAILABLE` — slot mint berbayar tersisa (price > 0).
  - `🥚 EGG_HATCHABLE` — egg sudah lewat masa inkubasi, bisa `requestHatch`.
  - `🔒 STAKED` — token di-stake, perlu cek `unstake`/`claim`.
  - `🔥 BURN_REWARD / BURN_SYSTEM_ACTIVE` — sistem burn aktif / ada reward burn.
  - `📦 SEALED_COUNT / 🎴 REVEAL_PENDING` — ada seal/reveal yang belum selesai.
- **Value:** aktivitas sekunder on-chain (Transfer `from != 0x0`, cache 24 jam di
  `../portfolio/state/nft_activity.json` — reuse cache portfolio, jangan scan ulang),
  harga mint (price/mintPrice), dan USD reward kalau token reward punya harga
  GeckoTerminal. **Floor harga NFT butuh browser/Element** (API Element/OpenSea
  berbayar) — kalau tidak ada pasar sekunder, katakan itu, jangan karang $0.
- **BNB → USD inline** di setiap angka (kurs live Binance, di-fetch tiap run).

## Konvensi & jebakan (penting)

- **`claimableOf` bisa return tuple, bukan uint.** Contoh PassAgentX:
  `claimableOf(address)` → `(uint256[] ids, uint256[] unclaimed, uint256 amount)`.
  Kalau di-decode sebagai uint, hasilnya angka raksasa sampah. Kontrak dengan
  return tuple harus di-decode khusus — lihat blok `if ca == "0x08b1..."` di
  `nft_check.py`. Kontrak baru yang punya view tuple: cek ABI dulu, tambahkan
  handler khusus.
- **A `REWARD_CLAIMABLE` / `SEALED_COUNT` flag can be a decode artifact or stale.** PassAgentX
  reported `claimableOf=96 (ids=[806])` while on-chain `claimOpen()=false` and `revealed()=false`
  (pre-reveal decode garbage); sidecoo reported `Seal: 1` while all three held tokens had
  `isSeal=0`. Before treating either as actionable, confirm on-chain: `claimOpen()`/`revealed()`
  for a reward flag, and `isSeal(id)` per real token id for a seal count.
- **Transferability probe (read-only).** To answer "can I transfer/sell this NFT", `eth_call`
  `transferFrom(wallet, 0x…dEaD, id)` and `safeTransferFrom(wallet, 0x…dEaD, id)` with `from` = the
  user's wallet: `0x` = transferable (no lock), revert = locked. Also read `getApproved(id)` for an
  existing approval. This is an `eth_call` only — no broadcast, so it stays inside the read-only rule.
- **`isStaking` / `pendingRewards` bisa address-scoped, bukan tokenId-scoped.**
  Contoh Shardblade `isStaking(address)` + `pendingRewards(address)`. Jangan
  pakai selector `isStaking(uint256)` untuk kontrak itu.
- **Vault staking tak terverifikasi: lokasi fungsi, buktikan alur approval, cek pool dulu.**
  Untuk vault staking tanpa source (Sourcify null) dan tanpa ABI, scan selector bytecode lalu
  cocokkan dengan kandidat (`stake(uint256[])`, `unstake(uint256[])`, `claim()`,
  `onERC721Received(...)`) — kehadiran selector membuktikan fungsi itu ada. Lalu simulasikan
  `stake` dari wallet TANPA approval dulu: revert `0x` generik (bukan custom error) berarti vault
  menarik NFT via `transferFrom`, jadi user harus `approve`/`setApprovalForAll` vault dulu;
  sukses berarti tanpa approval. Dua-duanya gas-only. Sebelum merekomendasikan, baca saldo token
  reward di vault (mis. `balanceOf(USDT)` vault) — pool mendekati nol di vault opak bikin staking
  tidak layak karena NFT terkunci, dan vault renounced tak terverifikasi tidak ada yang
  memperbaiki `unstake` yang rusak.
- **`mintsLeft` ≠ selalu gratis.** Kalau `price`/`mintPrice` > 0, itu paid mint.
  Script sudah membedakan: free pakai `freeLeft/freeFor/freeRemaining/canFreeMint`,
  paid pakai `mintsLeft` + price.
- **`🎁 FREE_MINT_AVAILABLE` ≠ gas-only free.** Sinyal nft_check cuma bilang "ada
  alokasi free per wallet". Kontrak bisa `freeLeft>0` TAPI `mint(uint256)` masih
  `payable` dengan `PRICE>0` (Glaciera: `free=freeFor(wallet,qty); require(msg.value
  == (qty-free)*PRICE)`). Porsi free baru benar-benar value-0 kalau `free >= qty`.
  Konfirmasi gas-only: baca source payment-check-nya, hitung `freeFor(wallet, qty)`,
  lalu `eth_call mint(qty)` dari wallet dengan `value:0` — return `0x` (tanpa revert)
  = gratis. Jangan tembak mint dari flag nft_check saja; verifikasi dulu.
- **Owner live tetap flag untuk free mint — tapi cek klausa clawback.** Owner bisa
  `withdraw`/`setMintOpen`/`transferOwnership` tanpa bisa mengambil NFT kamu selama
  ABI tak punya fungsi transfer/burn/clawback milik owner. Untuk mint gratis (value 0)
  risiko ke W kecil; untuk mint berbayar (value > 0) owner live = hard-block (bisa
  tarik hasil). Sebelum menyarankan, baca fungsi yang hanya owner bisa panggil.
- **Egg / token id non-enumerable.** `tokenOfOwnerByIndex` sering kosong (wallet
  pegang token tapi kontrak tidak enumerable, atau index berbeda). Jangan simpulkan
  "tidak punya aksi" hanya karena id kosong — untuk kontrak yang relevan, cari id
  via decode `Transfer` event di tx receipt (`find_ids.py`), atau handler khusus.
  Kalau `tokenOfOwnerByIndex` DAN scan `Transfer` `eth_getLogs` dua-duanya kosong
  (sidecoo: mints >3M blok lalu, di luar window), **cek log draw/reveal proyek**
  (`~/.hermes/cron/output/<proyek>/*.log` berisi `token_ids` yang di-draw untuk
  wallet) lalu konfirmasi dengan `ownerOf(id)` — itu sumber id yang valid dan cepat.
- **ABI tidak selalu ada.** Sourcify 404 untuk kontrak tanpa source terverifikasi
  (mis. Alchemister, Forge Robotics). Kontrak itu dilewati — jangan klaim
  "tidak ada aksi" kalau ABI-nya tidak pernah terverifikasi; tandai.
- **Jangan tambah aksi baru tanpa verifikasi selector.** Selalu cek ABI
  (`sourcify.dev/server/v2/contract/56/<ca>?fields=abi`) sebelum percaya return.
- **Batch `eth_call` dalam chunk ~120, bukan satu-per-satu.** Satu-per-satu untuk
  puluhan kontrak × puluhan view bisa tembus timeout 300s; chunk JSON-RPC bikin
  satu run ~24 detik. `nft_check.py` sudah pakai chunk — kalau menambah kontrak
  atau view, jangan balik ke loop individual.
- **`nft_check.py` bisa lewat 420s — jalankan di BACKGROUND, bukan foreground.**
  Angka "~24 detik" di atas sudah basi: seiring bertambahnya kontrak/wallet yang
  dipantau, scan tembus timeout default 180s bahkan 420s dan di-kill. Jalan
  amannya: `terminal(background=true, notify=true)` lalu selesaikan hal lain
  sambil nunggu — hasil masuk otomatis. Jangan tunggu foreground dengan timeout
  default; itu buang waktu dan tidak pernah selesai.
- **Normalisasi case di DUA sisi saat cocokkan nama ABI.** `nft_check.py` pernah
  gagal diam-diam (semua kontrak "tidak ada aksi") karena nama fungsi di-lowercase
  tapi key tabel selector tidak — `mintOpen` vs `mintopen` tidak cocok, probe
  dilewati, dan hasilnya false negative. Kalau set `fns` di-lowercase, key juga
  harus di-lowercase (`.lower()` di kedua sisi).
- **Cari token id via decode `Transfer` di tx receipt, bukan `eth_getLogs` scan.**
  Scan `eth_getLogs` dengan filter `from=0x0` gagal menemukan id walau mint jelas
  terjadi (window terlalu sempit / RPC tidak return log besar); decode receipt dari
  tx history (`find_ids.py`) selalu berhasil. Prioritas: tx receipt > getLogs.
- **`eth_getLogs` ke publicnode harus single-object JSON, bukan list/batch.**
  Kirim `{"jsonrpc":"2.0","id":1,"method":...,"params":...}` langsung (via
  httpx.post) — kalau dikirim sebagai array (list payload), publicnode balas
  `Invalid variadic value or array type`. `nft_check.py`'s `rpc()` sudah pakai
  format yang benar.
- **publicnode `eth_getLogs` cap 50.000 blok per query** (`exceed maximum block
  range: 50000`). Chunk window jadi ≤50k (mis. 3×50k ≈ 3 hari), sisipkan sleep
  ~1 detik antar query, dan siapkan retry — publicnode juga rate-limit
  (`-32005`) kalau dipukul beruntun.
- **Jangan simpulkan "tidak ada pasar sekunder" dari filter topic Transfer
  standar.** Standard ERC721 Transfer topic0 = `0xddf252ad1be2c89b69c2b068fc378daa952ba7f1`
  (40 hex). Beberapa kontrak Agent NFT (mis. PanduAGENT `0x4AB41152...`) emit
  topic0 32-byte penuh yang hanya share prefix 20-byte itu
  (`...f163c4a11628f55a4df523b3ef`) — filter `topics[0]==standard` balas 0 padahal
  event Transfer banyak. Sebelum menyimpulkan, query tanpa filter topics lalu
  hitung Counter topic0 aktual untuk lihat signature yang dipakai kontrak.
- **Reward token bisa transfer-blocked (honeypot) meski kontrak NFT-nya bersih.**
  Contoh SYMBOL: kontrak NFT verified `exact_match`, `claim` sim OK, tapi token
  reward `0x265b...` adalah ERC20 1667-byte yang `transfer`-nya **selalu revert**
  untuk siapa pun (termasuk holder asli dengan 20,000 token di chain) dan pair-nya
  reserves 0. Claim menambah saldo yang TIDAK BISA dipindah/dijual. Sebelum
  menyarankan claim, selalu uji `transfer` token reward dari holder nyata
  (bukan sim dari alamat yang balance-nya di-sim 0 — itu artefak).
- **Jangan pernah mint/claim/burn/stake dari skill ini.** Hanya laporan.
- **`claimable(user, X)` di pool claim bertanda-tangan adalah helper matematika, bukan saldo.**
  Di pool mining/earning di mana backend menandatangani `totalEarned` (EIP-712) dan kontrak
  membayar `totalEarned - claimed[user]`, getter `claimable(address,uint256)` mengembalikan
  tepat `totalEarned - claimed[user]` untuk `totalEarned` APA PUN yang kamu kirim — itu pengurangan
  murni, bukan saldo tersimpan. Memanggilnya dengan tebakan `1` mengembalikan `1` walau belum ada
  apa pun yang di-earn; jangan pernah baca sebagai "yang bisa ku-claim". State asli ada di
  `state(address)` → `(started, lastTime, amount, rate, cap, nextRate, nextCap, claimed)`;
  `amount` = claimable sekarang, `rate` = wei/jam. Dua jebakan di jalur itu: (a) `state()`
  REVERT kalau wallet belum memanggil `start()` — revert itu sinyal belum-mulai, bukan "nol"
  atau "rusak"; dan (b) docs bisa menunjuk kontrak legacy sementara yang live ada di konstanta
  JS site (PXIO 2026-11-15: `agent-skill.md` menyebut PxioMining lama yang `state()`-nya revert,
  yang live `PX_MINING_V2` ada di `econ.js`). Cari yang live: grep bundle site untuk konstanta
  `PX_MINING_V2`/`MINING`, dan pastikan `state(wallet)` me-decode struct nyata sebelum dipercaya.
  Earning butuh `start()` dulu (biasanya gas-only, value 0) — setelah itu `amount` bertambah
  pada `rate` sampai `cap`, lalu `claim(totalEarned, deadline, sig)` membayarnya.

## Script pendukung

- `references/marketplace-listing-read.md` — baca listing aktif market on-chain (floor/histogram, no
  browser/key) + pitfall decode: `getListing` returns `(seller, price)` word0/word1, dan zero-address
  check harus bandingkan full 64-hex word (`"0"*64`), bukan `"0x"+"0"*40`.
- `scripts/nft_check.py` — laporan utama (fast path).
- `scripts/probe_actions.py` — probe generik semua view (debug, lambat per kontrak).
- `scripts/probe_special.py` — decode tuple/address-scoped untuk kontrak khusus.
- `scripts/find_ids.py` — cari token id non-enumerable via Transfer log.

## Monitor PAX (PassAgentX reward)

`~/.hermes/scripts/pax_monitor.py` (+ `pax_monitor.sh` wrapper) — cron job
`pax-monitor` (`843083377f07`, 30m, no_agent, deliver=origin).

**Read-only.** Memantau kapan PAX bisa di-klaim & dijual:
- **A. Claim readiness:** `claimOpen()`, `revealed()`, `mintTimeLeft()`,
  `claimableOf(wallet)` → ids + unclaimed + amount.
- **B. Marketability:** Pancake V2 pair WBNB/USDT + `getReserves()` (liquidity).
- **C. Token sanity:** `totalSupply` (fixed 1e9), balance user, transfer dari
  holder nyata (bukan honeypot).

**Change-gate:** output hanya saat ada perubahan state (deterministik).
`mint_left` TIDAK boleh masuk snapshot (berubah tiap blok → gate tak pernah diam).
State: `~/.hermes/config/pax_monitor/state.json`.

### Pelajaran decode (penting)
- **`claimableOf` head[2] = amount LANGSUNG**, bukan offset. `(uint256[] ids,
  uint256[] unclaimed, uint256 amount)` → head = [offset_ids, offset_uncl, amount].
  Jangan decode amount via offset; itu akan membaca offset ids (mis. 96) sebagai
  amount. Ini sudah jadi bug nyata.
- **`rewardOf` revert pre-reveal = NORMAL.** `_tierReward` tersembunyi sampai
  `revealed()`; `claimableOf` hanya menambah amount `if (revealed)`. Jadi amount=0
  sebelum reveal bukan error, laporkan "belum diketahui".
- **`_tierReward = [1_000_000, 500_000, 250_000, 150_000, 100_000, 75_000]`
  whole PAX** per pass (Obsidian→Bronze); `rewardOf(id) = _tierReward[tierOf(id)]
  * 1e18` wei. Tier 2 (Diamond) = 500,000 PAX, bukan 96.
- **`urllib.request` → `timeout` di `urlopen`, bukan di `Request`**; tambah
  `User-Agent` header atau publicnode balas 403.

## Batasan yang diketahui

- Sourcify 404 untuk kontrak tak terverifikasi → kontrak itu tidak bisa dianalisis.
- Browser Chromium mungkin tidak tersedia di host → floor Element tidak bisa
  di-scrape dari agent; user buka sendiri di browser.
- Reward token tanpa DEX price → nilai USD tidak bisa dihitung; laporkan jumlah
  tokennya saja.
