# hermes-bsc

Agent untuk urusan mint di Binance Agentic.

Repo ini sekarang juga berfungsi sebagai **arsip Binance Agentic Wallet (BAW) /
BSC** setelah agent berpindah dari BAW ke pekerjaan lain. Semua isinya adalah
referensi beku — tidak ada yang live. Untuk melanjutkan pekerjaan BAW nanti,
pulihkan berkas dari repo ini. Riwayat `main` asli tetap dipertahankan lewat
merge unrelated-history.

---

# binance-agentic-wallet-archive

Arsip segala hal yang berhubungan dengan **Binance Agentic Wallet (BAW)**,
dibuat 2026-11-27 saat user berhenti dari BAW.

## Isi

| Path | Apa itu | Sumber salinan |
|---|---|---|
| `skills/binance-agentic-wallet/` | Skill pengetahuan BAW utama: `SKILL.md` 25KB + 18 dokumen `references/` (auth, send, swap, defi, orders, gas, approvals, x402, agent-id launches, free-mint hunter, security, dll) + 1 skrip (`agent-id-exclusive-token-launches.mjs`) | `~/.agents/skills/binance-agentic-wallet` (dulu symlink dari `~/.hermes/skills/`) |
| `.agents/skills/binance-agentic-wallet/` | Salinan skill BAW asli seperti pertama kali dikemas di repo ini | commit `main` pertama |
| `skills/sign-baw/` | Alur sign-in/re-auth BAW via QR (`SKILL.md`) — jebakan kedaluwarsa sesi, shortcut `ALREADY_CONNECTED`, cek legitimasi QR pihak ketiga | `~/.hermes/skills/sign-baw` (+ 8 salinan identik di `~/.hermes-mkf*/skills/`) |
| `skills/bsc-wallet-ops-snapshot/` | Snapshot skill BSC balance/transfer generik **pada saat BAW dihapus** (memuat baris alamat BAW). Versi live masih ada, tanpa BAW. | `~/.hermes/skills/bsc-wallet-ops` |
| `cron-export/` | Definisi job cron BSC/BAW yang dihapus dari instance Hermes live sebelum cleanup | Hermes cron store |
| `data/baw/session.json` | State sesi BAW (223 byte) | `~/.baw/session.json` |
| `data/baw/rwa-tokens.json` | Cache metadata token RWA (302KB) | `~/.baw/rwa-tokens.json` |
| `data/baw_cli_path.txt` | Lokasi biner CLI `baw` | `which baw` → `/usr/bin/baw` |

## Alamat penting (referensi)

- **BAW (Binance Agentic Wallet), BSC/EVM:** `0x1b8cdb9e482f64d016a9dd8cce82b8258681bb8b`
  - Solana: `ShWieykuxzGf5VSgPWFyR6siwoxRaCyt2nvzyxKvuzT`
  - Penyimpanan kunci: dikelola infrastruktur Binance Agentic Wallet — **tidak ada private key lokal di server ini.**
  - Aksi terakhir sebelum pengarsipan: ~95% BNB dipindahkan ke `0xa74048c1b70a3a6de807e543b2994c3d9c5910db`; sisa saldo ≈0.000755 BNB (debu).
- **Wallet yang masih aktif (TIDAK diarsipkan, masih dipakai):**
  - TermiX EOA (worker): `0xbA2211b8B64cB64B20b449D575E1D539727E8e34` — kunci di `~/.termix_eoa_wallet.txt`
  - Wallet signing Solana make.fun: `27G3VePwgerKYS2KZz3qWMUzQv2kFakGHwqp7Ms8aLS4`

## Yang dihapus lokal (dan hanya ada di sini)

- `~/.agents/skills/binance-agentic-wallet/` (+ symlink `~/.hermes/skills/`-nya)
- `~/.hermes/skills/sign-baw/` (+ 8 salinan identik di `~/.hermes-mkf*/skills/sign-baw/`)
- `~/.baw/` (session.json, rwa-tokens.json)
- Baris BAW di `bsc-wallet-ops/references/wallets-on-record.md` versi live
- Entri alamat BAW dari memory profil aktif
- 11 job cron BSC/BAW (definisinya disimpan di `cron-export/`)

## Yang sengaja dipertahankan (bukan spesifik BAW)

- `~/.hermes/skills/bsc-wallet-ops/` — operasi balance/transfer BSC generik, masih dipakai untuk TermiX & wallet lain.
- `~/.hermes/scripts/wallet_tracker/` — pelacakan smart-wallet lintas banyak wallet, tidak terikat BAW.
- Biner CLI `baw` di `/usr/bin/baw` — dibiarkan di tempatnya; tidak berbahaya tanpa skill/sesi BAW.
