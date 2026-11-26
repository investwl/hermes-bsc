# Deep-audit probes (BSC, chain 56)

Semua dibaca dari `bsc-contract-audit/scripts/rpc.py` (stdlib-only) + RPC NodeReal. Bangun RPC dari config — jangan percaya env sesi:

```bash
KEY=$(python3.12 -c "import json;print(json.load(open('/home/ubuntu/.hermes/config/nodereal.json'))['nr_getAssetTransfers'])")
export RPC_URL="https://bsc-mainnet.nodereal.io/v1/$KEY"
S=/home/ubuntu/.agents/skills/bsc-contract-audit
```

## Profil & track

```bash
python3.12 $S/scripts/rpc.py block
python3.12 $S/scripts/rpc.py call $ADDR "ownerOf(uint256)(address)" 1   # sukses → NFT/MINT track
python3.12 $S/scripts/rpc.py call $ADDR "totalSupply()(uint256)"
python3.12 $S/scripts/rpc.py proxy $ADDR
python3.12 $S/scripts/rpc.py nbal $ADDR    # saldo BNB kontrak (wei)
```

## Sumber Sourcify (exact_match)

```bash
A=$(echo $ADDR | tr 'A-F' 'a-f')
curl -s "https://sourcify.dev/server/v2/contract/56/$A?fields=abi"     -o /tmp/abi.json
curl -s "https://sourcify.dev/server/v2/contract/56/$A?fields=sources" -o /tmp/src.json
python3.12 -c "import json;d=json.load(open('/tmp/src.json'));print(d['sources']['src/NAMEFILE.sol']['content'])"
```

- Sumber ada di `json['sources'][<file>]['content']`; file utama = yang bukan `node_modules/`/`lib/`.
- `?fields=match` bisa kembalikan None walau kontrak terverifikasi — bukti verifikasi adalah ABI/source berhasil dimuat, bukan field match.
- Baca **baris-per-baris** fungsi `mint`/`teamMint`/`withdraw`/`_update`/`_beforeTokenTransfer`/tax — selector scan saja tidak cukup (selector bisa library/dead-code).

## Getters yang umum dipanggil

- NFT: `name()`, `symbol()`, `maxSupply()`, `totalSupply()`, `mintOpen()`, `price()`/`cost()`, `MAX_PER_WALLET()`, `treasury()`/`TREASURY()`, `baseURI`/`tokenURI(1)`, `royaltyInfo`, `owner()`.
- Kontrak dengan `X_URL()`/`WEBSITE()` → sosial tertanam di kontrak (bukti terkuat).
- Loop getter: `for sig in "name()(string)" "symbol()(string)"; do python3.12 $S/scripts/rpc.py call $ADDR "$sig"; done`.

## Event topic0 / selector: `hashlib.sha3_256` BUKAN Ethereum keccak256

Python `hashlib.sha3_256` adalah **NIST SHA3-256, bukan keccak-256 asli yang dipakai Ethereum**. Digest-nya berbeda → menghitung topic0/selector dengan `hashlib.sha3_256(sig.encode()).hexdigest()` menghasilkan nilai yang TIDAK cocok dengan on-chain, dan `eth_getLogs` dengan topic itu balas 0 log — seolah "tidak ada mint" padahal ribuan. Pakai `eth_utils.keccak` (atau `Crypto.Hash.keccak` dengan `digest_bits=256`), JANGAN `hashlib.sha3_256`:

```python
from eth_utils import keccak
topic0 = '0x' + keccak(text='Transfer(address,address,uint256)').hex()
# = 0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef (bukan hasil hashlib)
```

Kalau hasil Anda tidak sama dengan topic0 Transfer standar di atas, Anda salah hash — periksa kembali sebelum menyimpulkan log kosong.

## Topic filter `eth_getLogs`: address harus 32-byte padded

`topics` di `eth_getLogs` menerima nilai 32-byte (64 hex), bukan address telanjang. Filter `topics:[topic0, token_addr]` balas `Invalid params`. Pad dulu: `'0x'+'0'*24+token[2:].lower()`.

## Rekonstruksi holder dari log Transfer (tanpa GoPlus)

ERC-721: tokenId ada di `topics[3]`; `data` kosong (`0x`). ERC-20: tokenId/amount di `data`.

```bash
# Transfer(address,address,uint256) topic0
SIG=ddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef
# scan window 20000 blok, mulai dari block deploy
```

Per-wallet balance diakumulasi `+1` to / `-1` from. `91 log = 91 mint` dan `0 secondary` artinya tidak ada resale sama sekali (exit tak teruji).

**Filter topic0 Transfer** (jangan ambil semua log token): `topics:[TF]` supaya `Approval` (topic0 `0x8c5be1e5...`) tidak ikut dan merusak rekonstruksi balance. Approval punya `topics[2]`=spender, bukan receiver — tanpa filter, balance jadi absurd (1e60).

**Calldata `balanceOf` 72 char, bukan 104.** Bangun sebagai `'0x70a08231' + '0'*24 + addr[2:]` (=72 char). Menulis `'0x70a08231' + '0'*32 + addr[2:].rjust(64,'0')` menghasilkan 104 char (address double-padded + selector) → `eth_call` balas `0x0` padahal wallet pegang token → salah menyimpulkan "semua minter sudah dump". Verifikasi sekali terhadap holder yang diketahui sebelum percaya angka nol.

## Deteksi bundling / fake-wallet (launch berbayar)

Pertanyaan "apakah ada bundling / mint dari fake wallet pemilik" — metodologi:

1. **Rekonstruksi minters** dari log Transfer token: mint = transfer `from=factory` ke buyer, dan `amount % tokens_per_share == 0`. Jumlahkan per wallet.
2. **Rasio payer gas vs minter** (anti-funder-pusat): ambil `eth_getTransactionByHash` tiap tx mint, hitung sender unik. Kalau 1,473 minter = 1,473 sender unik, TIDAK ada satu wallet bayar untuk banyak mint = tidak ada proxy/funder pusat. Satu sender untuk puluhan mint = flag.
3. **Nonce minter** (anti-fresh-wallet): `eth_getTransactionCount` tiap top minter. Nonce tinggi (puluhan–ratusan) = wallet aktif lama, bukan fresh wallet yang baru dibuat untuk farming. Nonce 0–2 = suspicous.
4. **Owner/developer di daftar minters?** Cek apakah alamat owner muncul sebagai sender. Tidak muncul = bersih.
5. **Gate on-chain** (firewall terkuat): kalau `mint()` mewajibkan registry identity (`handleOf(wallet)` terdaftar + `ownerOf(keccak(handle)) == wallet`), setiap minter HARUS punya identitas terdaftar — spam fake-wallet butuh ribuan identitas asli. Baca guard dari source, bukan asumsi.
6. **Distribusi konsentrasi**: top-1 % dari minted. <10% top-1 = sehat (bundled biasanya top-1 30–60%).

Laporkan kesimpulan sebagai bukti struktural (rasio payer, nonce, konsentrasi, gate), bukan klaim "tidak ada bundling" tanpa data.

## `eth_call` payable: jangan salah baca `0x`

## `eth_call` payable: jangan salah baca `0x`

`eth_call` mengembalikan `0x` saat fungsi nonpayable sukses DAN saat revert tanpa return data. Untuk `mint(uint256)`/fungsi payable: **jangan** simpulkan sukses dari `0x` — baca sumber untuk guard `msg.value` (mis. `require(msg.value == cost)`), atau bandingkan dengan nilai `value` yang berbeda. `rpc.py call` tidak mengirim `value`; untuk nilai, pakai `eth_call` JSON-RPC manual dengan objek `{from,to,data,value}`.

## `eth_call` hand-built: `from` = caller (wallet), `to` = contract

Meletakkan alamat kontrak (atau alamat salah) di `from` membuat RPC mengembalikan `result: null` TANPA string revert — tampak seperti fungsi mati. Bangun `{from: WALLET, to: CONTRACT, data, value, gas}`; `result: null` berarti call-nya gagal, bukan kontrak revert.

## Multi-word struct getter: RPC bisa balas SEMUA NOL — verifikasi dengan field non-zero

`eth_call` ke getter yang mengembalikan **struct besar** (mis. `sales(token)` → 6 word) bisa balas semua `0x0` di beberapa RPC BSC (`bsc-dataseed*`) padahal single-word getter di kontrak yang sama bekerja. Node tertentu tidak mengembalikan return struct dengan benar (atau rate-limit). Gejala: `sales().minted` terbaca 0 padahal `eth_getBalance(factory)` sudah 300+ BNB (mint jelas jalan).

- **Single-word getter** (`totalSharesOf`, `SHARE_PRICE`, `balanceOf`) andal di semua node; **struct multi-word** flaky. Kalau minted terbaca 0 tapi balance kontrak >0, itu artefak RPC, bukan "belum ada mint".
- **Fix**: coba ulang dengan node lain / retry; atau bandingkan minted terhadap jumlah tak langsung (factory balance ÷ share price) untuk sanity-check. Jangan laporkan "0 minted" tanpa cross-check balance.

## Verifikasi source ≠ deployed (getter Sourcify revert)

Getter dari ABI Sourcify yang **revert on-chain** = deployed impl beda dari versi verified source. Jangan berhenti: probe selector yang dihitung sendiri dari nama fungsi (`python3.12 -c "from Crypto.Hash import keccak; ..."`) — banyak yang ternyata bekerja (`SHARE_PRICE()`, `sales(address)`), dan nama fungsi yang benar hanya ketahuan dari source (mis. `totalSharesOf(address)` bukan `totalShares()`). Hitung ulang selector dari **signature di source verified**, bukan dari ABI lama.

## Token pra-pool / tanpa pair

- `getPair == 0x0` (belum ada LP) → honeypot.is mengembalikan `isHoneypot`/`buyTax`/`sellTax` semua null (butuh pair untuk simulasi); Binance API `buyTax`/`sellTax` juga null. Tandai honeypot/tax UNKNOWN, jangan "clean", dan resale belum terbukti sampai ada pair.
- Mint yang membagikan token: bandingkan `totalSupply` token terhadap (share_terjual × token_per_share). Kalau jauh lebih besar, kelebihannya dialokasikan DI LUAR penjualan — probe `balanceOf` tiap kontrak dikenal (Mining/treasury/Vault/team) dan bandingkan dengan klaim "zero team allocation". ~99% supply di luar pembeli = temuan konsentrasi/transparansi meski counter mint terlihat sehat.

## Catatan skor vs artefak

- `audit_batch.py` tidak menerima `--x`/`--site` → kandidat sah bisa dapat `social validation failed (-100)` dan skor 0/68. Itu artefak gate, bukan temuan kontrak. Laporkan verdict dari deep-dive (sumber), sebutkan gate konservatifnya.
- `-12 withdraw()` / `-10 mint custom payable` adalah penalti generik selector — verifikasi dengan sumber: `withdraw` bisa hanya rescue ETH tak sengaja (bukan drain), mint bisa punya guard benar.
