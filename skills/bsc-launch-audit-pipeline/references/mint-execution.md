# Eksekusi Mint BSC (setelah audit lolos)

Resep eksekusi mint gas-only / berbiaya pada kontrak BSC yang SUDAH diaudit dan disetujui user. Hanya dipakai ketika user secara eksplisit memerintahkan mint pada kontrak tertentu ("Mint <NFT> for me..."). Bukan langkah otomatis pipeline audit.

## Prasyarat

1. **Alamat wallet dari `baw wallet address` (sumber kebenaran), bukan memori.** Validasi `len(addr)-2 == 40` sebelum encode apa pun.
2. **devMode ON**: `baw wallet settings --json` → `data.devMode.enabled == true` dan `expiresAt` belum lewat. Kalau off, minta user aktifkan di Binance App (Agentic Wallet → Settings → Developer Mode).
3. **Audit selesai** dan user sudah setuju kontrak itu (lihat pitfall divergensi di SKILL.md).

## Alur dua-langkah (preview → execute)

```bash
# 1. hitung harga (costFor) dulu
python3.12 -c "from Crypto.Hash import keccak; k=keccak.new(digest_bits=256); k.update(b'costFor(address,uint256)'); print(k.hexdigest()[:8])"
# 2. build calldata mint(N): selector mint(uint256) = a0712d68
CALldata=0xa0712d68$(printf '%064x' N)
# 3. preview
baw contract-call preview --binanceChainId 56 --from 0xWALLET --to 0xKONTRAK --value 0 --inputData $CALldata --json
# 4. tunjukkan parsedTx + risks + balanceChanges ke user, minta konfirmasi eksplisit
# 5. execute dengan requestId
baw contract-call execute --requestId <requestId> --json
```

- `--value` dalam **wei** (1 BNB = 1000000000000000000). Mint gratis = `--value 0`.
- `mint(uint256)` selector = `0xa0712d68` (terverifikasi).
- Preview sukses = `simulationCode: 000000000`; `balanceChanges` menunjukkan token yang diterima; `risks.riskDetails` kosong = aman. Jangan `execute` kalau preview error.
- `execute` mengembalikan `BROADCASTED` + `txHash` (broadcast langsung) atau `PENDING_CONFIRMATION` (user approve di App).

## Mint yang belum buka: jadwalkan cron one-shot, jangan tunggu-tanya

Kalau audit PASS dan `DOORS_OPEN`/`mintOpen` masih di masa depan (getter atau konstanta `uint256 constant ... = <unix>` di source), JANGAN duduk menunggu atau polling — buat cron one-shot yang menembak tepat saat open:

```bash
# baca open unix dari source/konstanta, lalu konversi ke LOCAL (Asia/Jakarta) sebelum scheduling
date -d @1794477600 "+%Y-%m-%dT%H:%M:%S"        # UTC
TZ=Asia/Jakarta date -d @1794477600 "+%Y-%m-%dT%H:%M:%S"   # jadwal ini yang dipakai
```

Prompt cron HARUS self-contained (fres session, no context): alamat kontrak, wallet, selector, value 0, urutan eth_call → `baw preview` → `execute` tanpa konfirmasi kalau standing rule AUTO-MINT gas-only user berlaku. Set `deliver: origin` agar hasilnya kembali ke chat ini.

- **Pitfall timezone: `DOORS_OPEN` adalah unix UTC, tapi schedule cronjob dibaca di timezone profil (+07).** Menaruh waktu UTC mentah (mis. `2026-11-12T10:00:00`) ditolak sebagai "in the past" saat profil +07. Konversi dulu ke Asia/Jakarta (`TZ=Asia/Jakarta date -d @<unix>`) sebelum menjadwalkan. Jangan hand-hitung: pakai `date -d @<unix>`.
- **Pitfall selector: entry free mint TIDAK selalu `mint(uint256)`.** Launcher/fair-mint sering pakai fungsi 0-arg bernama (`claimFree()`, `openPool()`). Baca ABI Sourcify (`?fields=abi`) untuk nama & argumen asli, lalu hitung selector via `python3.12 -c "from Crypto.Hash import keccak; ..."` — jangan asumsikan `0xa0712d68`.

## Verifikasi pasca-mint (wajib)

```python
# receipt: status 1, cari log Transfer (topics[0]==ddf252...), topics[2] = penerima, topics[3] = tokenId
# balanceOf(wallet) == jumlah mint; gas cost = gasUsed * gasPrice
```

Konfirmasi ke user: txHash, tokenId, blok, value 0/berbayar, biaya gas USD.

## Pitfall

- **Simulasi `eth_call` mint tidak menjamin sukses di rantai** — kalau ada gate (Agent ID, allowlist, mintOpen), preview `baw` menangkapnya via simulasi, tapi `costFor` bisa return 0 tanpa mengecek gate. Selalu cek gate (balanceOf Agent ID, mintOpen) sebelum menganggap mint gratis aman.
- **Mint di-gate `msg.sender == tx.origin` → BAW preview 351805 selamanya, dan execute IMPOSIBLE.** Backend BAW re-simulasi pakai `tx.origin` sendiri (bukan wallet user), jadi guard `OnlyWallets()` revert di simulasi walau eth_call langsung dari alamat user sukses (cek: `eth_estimateGas`/`eth_call` dengan `value:0x0` dari `from:wallet` — kalau ini sukses, mint beneran jalan). `--gasLimit` TIDAK membantu (cap, bukan bypass). Yang fatal: `execute` butuh `requestId` dari preview, dan preview tidak pernah menghasilkan requestId kalau simulasi tolak → **tidak ada jalur BAW sama sekali**. Jangan putar-putar cari flag; jalur jujurnya satu: **broadcast manual** di Binance App (buka halaman mint / BscScan Write Contract, panggil `mint(N)` value 0). Sampaikan ke user: mint terverifikasi jalan, tapi backend BAW nolak — beri calldata + value + gas manual, biarkan user yang eksekusi.
- **Kontrak website ≠ kontrak post.** Sebelum eksekusi, bandingkan: bytecode (diff region = konstanta embedded), getter `TREASURY()`/`owner()`/`WEBSITE()`/`X_URL()`, status Sourcify, `mintOpen`. Kalau treasury kontrak website = EOA owner (bukan treasury resmi) atau kontrak tidak terverifikasi, TUNJUKKAN ke user dan minta keputusan — jangan eksekusi diam-diam.
- **`?fields=match` pada Sourcify v2 mengembalikan `invalid_parameter`** — baca `match` di root response biasa, atau `?fields=abi` (null kalau unverified).
- **Jangan pakai `hashlib.sha3_256` untuk selector** — itu FIPS SHA-3, bukan keccak-256 EVM. Pakai `Crypto.Hash.keccak` via `python3.12` (modul Crypto tidak ada di interpreter execute_code 3.14).
- **`bsc-rpc.publicnode.com` balas HTTP 403 untuk `eth_call` ber-`from`/`value` DAN `eth_getTransactionReceipt` mentah** — node-nya hidup (baca `rpc.py` tanpa from/value tetap jalan), tapi menolak payload yang dibangun manual. NodeReal (`~/.hermes/config/nodereal.json` field `nr_getAssetTransfers`) sering 429 (kuota). Untuk verifikasi receipt atau simulasi mint ber-gate/berbayar, fallback ke `https://bsc-dataseed.binance.org` (atau `1rpc.io/bnb`) — itu menerima `from`/`value` dan `eth_getTransactionReceipt`. Jangan anggap 403 = kontrak mati atau tx gagal.
- **`baw preview` `balanceChanges[].tokenId` adalah id SIMULASI, bukan yang benar-benar di-mint.** Preview berjalan di blok/state berbeda dari tx yang di-broadcast, jadi tokenId-nya bisa beda (contoh nyata: preview bilang 441, receipt log bilang 967). Jangan laporkan tokenId dari preview sebagai hasil — baca `topics[3]` dari log ERC-721 `Transfer` (topic0 `0xddf252ad...`) di receipt yang sudah mined, itulah satu-satunya sumber kebenaran.
