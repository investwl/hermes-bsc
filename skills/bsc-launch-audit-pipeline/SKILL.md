---
name: bsc-launch-audit-pipeline
description: Run the 5-stage BSC launch audit (contract, curve, X, site).
metadata:
  author: hermes
  version: "1.0.0"
  license: MIT
  whenToUse: The user names a BSC launch candidate (contract address, or a post describing one with contract/X/site) and wants the same 5-stage check the smart-wallet-tracker uses, or the cron output is missing a stage and must be re-run manually.
---

# BSC Launch Audit Pipeline (5 tahap)

## When to Use

User menyebut kandidat launch BSC (alamat kontrak, atau post yang menyebut kontrak + X + situs) dan minta pengecekan yang sama dengan smart-wallet-tracker, atau output cron kurang satu tahap dan harus dijalankan ulang manual. Bukan untuk audit rubrik satu kontrak (`bsc-contract-audit`) atau curve saja (`launch-curve-audit`).

Skrip: `~/.hermes/scripts/stage_checks.py` (5 tahap, per kontrak) → `mint_audit_pipeline.py` (agregasi, stdin JSON-lines) → `unified_mint_monitor.sh` (tracker → discovery → pipeline). Dipakai oleh cron `smart-wallet-tracker` dan `x-alpha-bsc-track`; untuk pengecekan manual cukup panggil `stage_checks.py` langsung. Kalau user hanya minta audit satu kontrak + rubrik, pakai skill `bsc-contract-audit`; ini adalah gate gabungan 5 tahap.

## Prosedur

1. **Jalankan 5 tahap untuk satu kontrak** (manual / saat kandidat spesifik):

```bash
cd ~/.hermes/scripts
python3.12 stage_checks.py 0xKONTRAK --name "Nama" --symbol SYM --x handle --site https://situs
```

   `--x` dan `--site` adalah KLAIM (dari post/user) — dipakai sebagai bukti awal, bukan bukti final. Output: 5 bagian bernomor (audit kontrak, launch curve, akun X, website, smart-wallet mint) + verdict AVOID/REVIEW/PASS.

2. **Agregasi kandidat** (jalur cron): pipeline membaca JSON-lines dari stdin `{"contract":"0x…","source":"…","x":"…","site":"…","name":"…","symbol":"…"}`.

3. **Deep-audit** saat user minta "deep": baca sumber Sourcify baris-per-baris (lihat `references/deep-audit-probes.md`) dan nilai dengan rubrik MINT/TOKEN dari skill `bsc-contract-audit`, bukan hanya selector scan.

4. **Eksekusi mint (hanya atas perintah eksplisit user, setelah audit + konfirmasi)**: `baw contract-call preview` → tunjukkan parsedTx/risks/balanceChanges → konfirmasi → `execute --requestId` → verifikasi receipt (status 1 + log Transfer + tokenId). Resep lengkap: `references/mint-execution.md`.

## Operasional cron job (bukan audit)

- **Menghapus cron job = `action=remove`, BUKAN `delete`.** `cronjob_manage action=delete` menjawab "Unknown cron action 'delete'". Setelah job one-shot selesai (state `completed`, mis. auto-mint sudah jalan), bersihkan dengan `action=remove` + `job_id`. Kalau ragu nama action, `tool_describe` dulu; jangan tebak.
- **Token free-mint bisa balance 0 sementara sampai event launch** — token yang di-claim sering belum didistribusikan (masih di kontrak/hall) sampai pool terbuka. Verifikasi klaim lewat EVENT di receipt (`FreeShareBooked`/`Minted`), bukan `balanceOf` — balance 0 ≠ claim gagal kalau event ada. Laporkan balance 0 sebagai "menunggu distribusi saat launch", bukan kegagalan.

## Aturan selalu-on

- **Laporan Bahasa Indonesia**, per kandidat, label `1.`–`5.`.
- **Setiap angka BNB disertai USD inline** di tempat itu (rate BNB/USD live, refresh per sesi).
- **Sumber tidak terverifikasi → tulis `belum terverifikasi`, JANGAN `aman`.**
- **Jangan mengeksekusi mint/transaksi** tanpa perintah eksplisit user untuk kontrak itu.
- **Alamat wallet baca dari `baw wallet address` (sumber kebenaran), bukan memori** — memori bisa typo (pernah 39-hex → `costFor` dihitung untuk alamat salah). Validasi `len(addr)-2 == 40` sebelum encode apa pun.
- **Kontrak website ≠ kontrak post.** Kalau user minta mint via kontrak yang di-embed website, bandingkan dulu dengan kontrak yang disebut post: bytecode (diff region = konstanta embedded), `TREASURY()`/`owner()`/`WEBSITE()`/`X_URL()`, status Sourcify, `mintOpen`. Kalau treasury kontrak website = EOA owner (bukan treasury resmi) atau kontrak tidak terverifikasi, TUNJUKKAN divergensi ke user dan minta keputusan — jangan eksekusi diam-diam.
- **Nilai `audit_batch.py` konservatif**: skor <90 memicu AVOID, dan karena audit_batch tidak menerima `--x`/`--site`, kandidat yang sah bisa dapat `social validation failed (-100)` / skor 0 — artefak, bukan cacat kontrak. Deep-dive (baca sumber) mengalahkan skor; sebutkan artefak itu eksplisit, jangan laporkan sebagai temuan.
- **`withdraw()` onlyOwner bukan otomatis = drain** (penalti generik -12): kalau art/metadata terkirim instan saat mint (on-chain, tanpa reveal/IPFS), withdraw cuma mengumpulkan fee mint setelah buyer sudah pegang aset — bukan pre-delivery drain. Verifikasi dari sumber: cek ada/tidaknya reveal gate & kapan aset benar-benar sampai ke buyer.
- **`setRoyalty(address,uint96)` mutable sering lolos selector-scan batch** — batch cek `baseURI_mutable` tapi TIDAK cek royalty mutable. Royalty receiver+fee yang bisa diubah tanpa cap (mis. ke 100%) = temuan anti-manipulasi nyata, kurangi skor meski batch bilang aman. Baca `setRoyalty`/`setDefaultRoyalty` dari sumber.
- **`mintFree(uint256)` di ABI-scan bisa artefak**: sumber exact_match bisa cuma punya `mint(uint256)` — selector 4-byte yang kebetulan cocok. Cross-check nama fungsi di sumber sebelum dijadikan temuan.
- **Mint berbayar: verifikasi harga on-chain SEBELUM execute, dan jika beda dari yang disetujui user → berhenti, re-confirm.** `SHARE_PRICE()` / `price()` / `mintCost()` adalah getter on-chain; `msg.value` guard di `mint()` pakai `shares * SHARE_PRICE` dan revert `InvalidShares` kalau tidak persis — harga basi dari ringkasan sesi (bukan getter live) bisa meleset 10x. Kalau harga live ≠ angka yang user konfirmasi (2 shares @ 0.0002 padahal `SHARE_PRICE=0.001` → 0.002), jangan eksekusi; tampilkan harga sebenarnya + USD inline, minta keputusan ulang. Harga yang dicatat di ringkasan sesi BUKAN sumber kebenaran — baca getter.
- **Factory launchpad multi-token: mint butuh token address sebagai argumen, bukan handle/kuota per-token.** Pola StarsAI: satu factory mengelola banyak `sales[token]`; signature-nya `mint(address token, uint256 shares, address referrer)` (selector `0x0d4d1513`), bukan `mint(bytes32,uint32,bytes32,address)`. Baca ABI Sourcify untuk nama+argumen asli sebelum hitung selector — asumsi signature lama menghasilkan calldata salah yang selalu revert atau mint token salah.
- **"Deep audit yang skor N" → cross-reference dulu ke holding user.** Daftar kontrak yang skor N itu mayoritas cuma watchlist tracker, bukan yang di-mint user. Cek `balanceOf(wallet)` untuk SETIAP kontrak skor N (selector `0x70a08231` + alamat user, eth_call) — hanya `>0` yang benar-benar dipegang user dan layak di-deep-audit. Laporkan yang tidak dipegang sebagai "cuma dipantau, bukan milikmu" supaya user tidak mengira semuanya sudah di-mint.

- **Kontrak yang di-post sering BUKAN entri mint.** Pola forge/launch memisahkan sistem: ERC-721 aset (`hero`) cuma punya `forgeCards()`, sedangkan gerbang mint asli (`mintFree`/`mint`/`buyCards`), counter free, dan bonding curve hidup di kontrak `Forge`/`sale` terpisah (dipublikasi lewat view `hero.forge()` / `token.forge()` / `forge()`). Stage-check yang mengaudit kontrak aset memberi verdict AVOID "no mint function" + penalti -40 — ARTEFAK, bukan temuan. Saat verdict AVOID berbunyi "tidak ada fungsi mint", cari `forge()`/`sale()` di kontrak aset (atau peta config situs) dan audit kontrak itu untuk keputusan mint; audit kontrak aset hanya untuk resale/art. Kontrak Forge bersih BUKAN lampu hijau kalau pool free sudah habis — baca `freeMinted()` vs `FREE_TOTAL()`.
- **Getter free yang bertipe `uint256` di-key oleh AGENT ID, bukan address.** `freeQuotaLeft(uint256)`/`freeTaken(uint256)`/`inviteBonus(uint256)` memetakan per Agent ID; memanggil `freeQuotaLeft(1)` menjawab untuk agentId 1, bukan user. Ambil id user sendiri: `agentIdOf(wallet)` (atau `handleOf(wallet)` → keccak) lalu pass nilai itu. Literal kecil diam-diam membaca kuota orang lain.
- **`eth_getLogs` di node seed publik Binance diam-diam mengembalikan kosong.** `bsc-dataseed.binance.org` dan `bsc-dataseed*.defibit.io` menjawab `eth_getLogs` dengan `[]` untuk filter APA PUN (archive hilang) — terbaca sebagai "tidak pernah ada event", false negative yang menyembunyikan gelombang mint live. `bsc-rpc.publicnode.com` mengembalikan log TAPI rate-limit 403 pada loop ketat. Pakai publicnode dengan `time.sleep(0.3-0.5)` antar panggilan + retry 403, dan window `eth_getLogs` dalam irisan ≤5000 blok. Cross-check dengan getter `freeMinted()`/`cardsSold()` sebelum percaya kesimpulan nol-event.

## Pitfall (umum & sudah teruji)

- **Filter domain platform harus cocok domain UTUH / subdomain, bukan substring.** `"t.co"` adalah substring dari `sherwoodbelt.com` (belt.com) dan `"x.com"` dari `*myx.com` — substring match salah mengklasifikasikan situs proyek sebagai platform dan membuangnya dari hint. Match: `host in SET or host.endswith("."+p)`.
- **Handle X hasil tebakan (slug/symbol) HANYA sah jika nama proyek muncul di bio.** Handle yang dua sumber independen (tautan silang situs resmi `site` DAN klaim user/post `hint`) → otoritatif, terima. Handle guess saja → tolak. `guess` tanpa nama proyek di bio = bukan akun resmi.
- **Hint URL harus disanitasi sebelum dipakai**: strip `https://x.com/`, ambil segmen path terakhir, buang query — kalau tidak, handle jadi `https://x.com/usealchemist` (sampah).
- **X/website bisa terverifikasi terkuat dari kontrak sendiri**: baca getter `X_URL()`/`WEBSITE()` atau konstanta di sumber — kalau tertanam di kontrak terverifikasi, itu bukti, bukan tebakan.
- **Kunci NodeReal ada di `~/.hermes/config/nodereal.json` di field `nr_getAssetTransfers`** (bukan `key`). Bangun RPC: `https://bsc-mainnet.nodereal.io/v1/<value>`. Jangan percaya `RPC_URL` env sesi yang bisa placeholder basi — set dari config setiap run. **Jangan tempel kunci literal ke heredoc/one-liner** — kunci yang di-paste inline terpotong/rusak dan setiap `eth_getLogs`/`eth_call` balas `401 Unauthorized` di tengah probe. Export sekali (`export RPC_URL="https://bsc-mainnet.nodereal.io/v1/$(python3 -c "import json;print(json.load(open('/home/ubuntu/.hermes/config/nodereal.json'))['nr_getAssetTransfers'])")"`) lalu pakai `os.environ['RPC_URL']` di dalam script probe.
- **`binance_audit.sh` stdout BUKAN JSON murni.** Script mencetak JSON API lalu blok `--- summary ---`, jadi `json.load(open(f))` melempar `JSONDecodeError: Extra data`. Parse hanya nilai pertama: `d, _ = json.JSONDecoder().raw_decode(open(f).read()[open(f).read().find('{'):])`, atau `jq`/grep ke `{` pertama. Jangan masukkan seluruh file ke `json.load`.
- **Batasi runtime tracker agar cron tidak timeout**: `export TRACKER_SKIP_JITTER=1` (matikan sleep acak 3–8 menit), `MAX_TX_PER_WALLET=5`, enrich paralel `ThreadPoolExecutor(8)` (output deterministik karena wallet di-sort), pipeline `MAX_PER_RUN=3`, `STAGE_TIMEOUT=240`. Tracker serial >3 menit membuat monitor melewati timeout sebelum audit jalan.
- **Situs hasil tebakan (guess) hanya dipercaya kalau memuat alamat kontrak** — nama proyek + kata "crypto" mudah dipenuhi domain squatter. Situs dari hint/user cukup reachable + cocok nama.
- **`eth_call` yang mengembalikan `0x` pada fungsi payable bisa sukses ATAU silent-revert** — jangan simpulkan; baca sumber untuk melihat guard `msg.value`.
- **Decode struct RETURN word-per-member, JANGAN packed.** `eth_call` ke fungsi yang mengembalikan struct (mis. `config()`) meng-ABI-encode SETIAP member di word 32-byte sendiri: `{uint64,uint64,uint32,uint32,uint32,uint32,uint8}` = 7 word, satu per field. Kebiasaan packed-layout state (gabung beberapa `uint32`/`uint8` ke satu word) salah baca — `eggCap` terbaca 0 padahal 1000, `eggBaseBits` terbaca 1000 padahal 34, dan mint hidup tampak "sold out" atau sebaliknya. Decode word-per-word dari ABI output; jangan share slot dalam RETURN.
- **Angka "0 minted" di situs mint bisa placeholder pre-hydration, bukan state live.** Situs Next.js/SPA yang di-`web_extract` adalah HTML server-render SEBELUM hydration klien: tampil `0 / 8,000` dan banner "menunggu" padahal on-chain `totalMinted` sudah di cap dan `phase()` OPEN. Halaman nol BUKAN bukti mint masih buka — baca `totalMinted`/`totalSupply`/`phase`/`mintOpen` dari kontrak (pakai `from=user` untuk mint ber-gate) sebelum menyimpulkan ketersediaan.
- **Lot-mint supply reconciliation: `totalSupply() - MAX_LOTS * TOKENS_PER_LOT` = reserve yang tidak pernah diterima minter.** Untuk mint lot harga-tetap (reward per lot `TOKENS_PER_LOT`, cap `MAX_LOTS`), selisih itu milik pemegangnya, bukan bagian distribusi ke buyer — temuan anti-manipulasi. Bedakan mint pool vs dev bag dengan `balanceOf(contract)`: kalau kontrak sendiri memegang mayoritas sisa supply, itu pool distribusi yang dibayar ke buyer (bukan bag); kalau wallet tim/EOA yang pegang, itu insider allocation. Verifikasi split klaim situs (mis. 60% likuiditas / 40% treasury) terhadap `previewMint`/`quoteLots` yang mengembalikan cost/liquidity/treasury wei per lot — kalau `totalSupply` tidak cocok `MAX_LOTS * TOKENS_PER_LOT`, sebutkan selisihnya eksplisit.
- **`baw preview` `balanceChanges[].tokenId` adalah id SIMULASI, bukan tokenId yang benar-benar di-mint** (preview jalan di blok/state berbeda dari tx yang di-broadcast; contoh nyata: preview bilang 441, receipt bilang 967). Satu-satunya sumber kebenaran tokenId = `topics[3]` log ERC-721 `Transfer` (topic0 `0xddf252ad...`) di receipt yang sudah mined.
- **Verifikasi receipt: `bsc-rpc.publicnode.com` balas HTTP 403 untuk `eth_call` ber-`from`/`value` dan `eth_getTransactionReceipt` mentah** — node hidup (baca `rpc.py` tanpa from/value tetap jalan) tapi menolak payload manual. NodeReal (`~/.hermes/config/nodereal.json` field `nr_getAssetTransfers`) sering 429 kuota. Fallback ke `https://bsc-dataseed.binance.org` (atau `1rpc.io/bnb`) untuk receipt & simulasi ber-gate/berbayar. Jangan anggap 403 = kontrak mati atau tx gagal.

## Referensi

- `references/deep-audit-probes.md` — resep probe on-chain + baca sumber Sourcify + rekonstruksi holder dari log Transfer + deteksi bundling/fake-wallet (rasio payer-gas, nonce, konsentrasi, gate registry).
- `references/mint-execution.md` — resep eksekusi mint gas-only/berbayar (preview → execute → verifikasi receipt), selector `mint(uint256)` = `0xa0712d68`, pitfall divergensi kontrak website vs post, + alur jadwalkan cron one-shot saat `DOORS_OPEN`/`mintOpen` masih masa depan (konversi unix UTC → Asia/Jakarta) & selector entry free bisa fungsi 0-arg bernama (`claimFree()`), bukan hanya `mint(uint256)`.
- `references/state-lp-monitor.md` — checker state presale + LP pasca-launch (alert-on-change + state file, silent kecuali perubahan signifikan), getter multi-token factory, baca V3 `slot0()`/`liquidity()`.
