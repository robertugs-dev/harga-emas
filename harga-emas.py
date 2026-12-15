"""Ambil harga emas hari ini dan tambahkan ke harga-emas.json.
Dijalankan GitHub Actions setiap pukul 00.00 WIB. Cuma butuh Python bawaan.

Isi harga-emas.json (semua harga untuk 1 gram, kecuali usd = per troy ounce):
  global : [tanggal, usd_per_oz, idr_per_gram]
  antam  : [tanggal, harga_jual, buyback]
  hrta   : [tanggal, harga_jual, buyback]
"""
import datetime as dt
import html
import json
import pathlib
import re
import sys
import urllib.request

FILE = pathlib.Path(__file__).with_name('harga-emas.json')
WIB = dt.timezone(dt.timedelta(hours=7))
GRAM = 31.1034768
SIMPAN = 400  # hari riwayat yang disimpan
BULAN = ['jan', 'feb', 'mar', 'apr', 'mei', 'jun', 'jul', 'agu', 'sep', 'okt', 'nov', 'des']


def ambil(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (compatible; harga-emas-harian)'})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode('utf-8', 'replace')


def angka(s):
    return int(re.sub(r'\D', '', s))


def baca_antam(s):
    t = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', re.sub(r'<(script|style)[\s\S]*?</\1>', ' ', s))))
    m = re.search(r'Emas Antam (\d{1,2}) (\w{3})\w* (\d{4}).{0,40}?JUAL BUYBACK ([\d.]+).{0,40}? (\d\.\d{3}\.\d{3})', t)
    tgl = dt.date(int(m[3]), BULAN.index(m[2].lower()) + 1, int(m[1]))
    return [tgl.isoformat(), angka(m[4]), angka(m[5])]


def baca_hrta(s):
    # "Beli" = harga kamu beli, "Jual" = harga kamu jual kembali (buyback).
    m = re.search(r'Beli:\s*Rp\s*([\d.]+) \| Jual:?\s*Rp\s*([\d.]+)\. Update terakhir (\d{1,2})/(\d{1,2})/(\d{4})', s)
    return [dt.date(int(m[5]), int(m[4]), int(m[3])).isoformat(), angka(m[1]), angka(m[2])]


def baca_global(s):
    d = json.loads(s)
    return [d['date'], round(d['xau']['usd'], 2), round(d['xau']['idr'] / GRAM)]


SUMBER = {
    'global': ('https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@latest/v1/currencies/xau.min.json', baca_global),
    'antam': ('https://www.hargaemas.com/', baca_antam),
    'hrta': ('https://www.hrtagold.id/id/gold-price', baca_hrta),
}


def wajar(baru, lama):
    """Tolak angka salah baca: buyback harus di bawah harga jual, dan tidak melompat lebih dari 15% dari data terakhir."""
    if baru[1] <= 0 or baru[2] <= 0:
        return False
    return not lama or all(abs(b / a - 1) < 0.15 for a, b in zip(lama[1:], baru[1:]))


def gabung(daftar, baris):
    per_tgl = {r[0]: r for r in daftar}
    per_tgl[baris[0]] = baris
    return [per_tgl[k] for k in sorted(per_tgl)][-SIMPAN:]


def main():
    data = json.loads(FILE.read_text()) if FILE.exists() else {}
    gagal = []
    for nama, (url, baca) in SUMBER.items():
        daftar = data.get(nama, [])
        try:
            baris = baca(ambil(url))
            if not wajar(baris, daftar[-1] if daftar else None) or (nama != 'global' and baris[2] >= baris[1]):
                raise ValueError('angka tidak wajar: %s' % baris)
            data[nama] = gabung(daftar, baris)
            print(nama, baris)
        except Exception as e:  # satu sumber mati tidak boleh menggagalkan yang lain
            gagal.append(nama)
            print('GAGAL', nama, repr(e))
    if len(gagal) < len(SUMBER):
        data['diperbarui'] = dt.datetime.now(WIB).isoformat(timespec='seconds')
        FILE.write_text(json.dumps(data, separators=(',', ':')).replace('],[', '],\n[') + '\n')
    # Keluar dengan error supaya GitHub mengirim email kalau ada sumber yang berubah bentuk.
    sys.exit(1 if gagal else 0)


if __name__ == '__main__':
    main()
