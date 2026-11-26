# Checker state + LP (presale & pasca-launch) — cron tiap N menit

Untuk memantau proyek yang SUDAH di-mint user: baca state presale (minted/total shares, BNB di factory, balance user) dan begitu pool terbuka, baca LP V3 (harga, tick, liquidity). Laporkan HANYA saat perubahan signifikan — bukan tiap tick.

## Pola script (alert-on-change + state file)

```python
STATE = "/tmp/<project>_checker_state.json"
# baca state on-chain (lihat deep-audit-probes.md untuk getter & encode)
# pct = minted/total*100
report = force
if prev and pct - prev_pct >= 1.0: report = True       # progress +1%
if prev and (not prev.launched) and (launched or opened): report = True  # event launch
if prev and not prev.pool and pool: report = True        # pool pertama aktif
if not report:
    json.dump({...}, open(STATE,"w")); print("NO_CHANGE silent"); return
# kalau report: bangun pesan, simpan state, print
```

- **Silent kecuali berubah** supaya cron tiap 15 menit tidak spam 96 pesan/hari. Simpan state (`pct`, `launched`, `opened`, `pool`) ke file JSON; bandingkan di run berikutnya.
- **`--force`** flag untuk laporan paksa saat setup / permintaan user.
- Cron prompt: jalankan `python3.12 <script>`; kirim output hanya kalau bukan `NO_CHANGE silent` / `CHECK_FAIL`.
- **LP V3**: baca `slot0()` (selector `0x3850c7bd`), `liquidity()` (`0x1a686502`), `token0()` (`0x0dfe1681`), `token1()` (`0xd21220a7`). Harga dari `sqrtPriceX96`: `price = (sqrt/2^96)^2`; kalau token = token1, `1/price`. Getter pool hanya hidup SETELAH pool dibuat — bungkus try/except, pool belum ada = masih presale.
- **BNB/USD inline**: `https://api.binance.com/api/v3/ticker/price?symbol=BNBUSDT`.
- Cron `*/15 * * * *`, `deliver: origin` supaya update kembali ke chat user.

## Getter inti (StarsAI-style multi-token factory)

- `sales(token)` selector `0xc6b9f06a` + address → struct 6 word: creator, marketing1, marketing2, mode, launched, minted (minted di word ke-6, offset 160).
- `totalSharesOf(token)` `0x59dc7ce2`, `tokensPerShareOf(token)` `0xeef80951`, `SHARE_PRICE()` `0x71a2fbfa` (single-word, andal).
- `pool()` `0x16f0115b`, `opened()` `0x5f88eade` di token; `identityOf(token,wallet)` `0x9af2717e`.
- Encode address ABI word: `'0x'+selector+'0'*24+addr[2:]` (72 char) — lihat gotcha di deep-audit-probes.md.

## Pitfall: getter struct besar flaky di RPC publik BSC

Getter yang mengembalikan **struct multi-word** (mis. `sales(token)` 6 word) tidak andal di semua RPC publik:
- `bsc-dataseed*.binance.org` / `*.defibit.io` mengembalikan **semua word = 0** (bukan revert) — node ini gagal ABI-encode return struct besar, tapi andal untuk single-word (`totalSharesOf`, `SHARE_PRICE`, `balanceOf`).
- `bsc-rpc.publicnode.com` mengembalikan data benar tapi **403 rate-limit intermittent** (makin sering dengan beban) — hasil yang benar lalu tiba-tiba `403 Forbidden` dan `rpc()` harus fallback.
- **Jangan percaya satu hasil 0 untuk struct.** Verifikasi dengan getter lain: `totalSharesOf` (single) andal; minted dari struct harus konsisten dengan `BNB balance factory / sharePrice`. Kalau struct return 0 padahal factory berisi BNB, itu artefak RPC, bukan state 0.
- **Kombinasi retry yang terbukti:** coba publicnode dulu (satu-dua kali), lalu dataseed; untuk struct besar, ulangi publicnode karena dataseed TIDAK akan pernah mengembalikannya dengan benar. Jangan gunakan `sales()` sebagai satu-satunya sumber minted — cross-check dengan `eth_getBalance(factory)` (single, andal).
- **Encode `'0'*24+addr[2:]` dan `.rjust(64,'0')` menghasilkan byte IDENTIK** (verifikasi `p1==p2`) — perbedaan hasil antar-RPC bukan masalah encoding, murni flakiness node. Jangan buang waktu debug encoding; arahkan ke retry/cross-check.
