import os
import json
from datetime import datetime, timedelta
import requests
from bs4 import BeautifulSoup


def _temiz_url(val):
    if not val:
        return ""
    for satir in str(val).splitlines():
        s = satir.strip().strip("[]\"'`,; ")
        if s.startswith("https://") or s.startswith("http://"):
            return s.rstrip("/")
    return str(val).strip().strip("[]\"'`,; ").rstrip("/")


SUPABASE_URL = _temiz_url(os.environ.get("SUPABASE_URL", ""))
SUPABASE_KEY = (os.environ.get("SUPABASE_SERVICE_KEY", "") or "").strip().strip("\"'")

ANAHTAR_KELIMELER = [
    "alım", "personel", "memur", "işçi", "sözleşmeli",
    "sınav", "kadro", "öğretim", "uzman", "müfettiş", "başvuru"
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8",
}


def sayfa_getir(url):
    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        if resp.status_code != 200:
            return None
        for enc in ("windows-1254", "utf-8", "iso-8859-9"):
            try:
                resp.encoding = enc
                text = resp.text
                if "<a" in text or "İlan" in text or "ilan" in text:
                    return text
            except Exception:
                continue
        return resp.text
    except Exception as e:
        print(f"İstek hatası ({url}): {e}")
        return None


def gun_aday_urlleri(tarih_dt):
    yil = tarih_dt.strftime("%Y")
    ay = tarih_dt.strftime("%m")
    gun_tam = tarih_dt.strftime("%Y%m%d")
    return [
        f"https://www.resmigazete.gov.tr/ilanlar/eskiilanlar/{yil}/{ay}/{gun_tam}-4.htm",
        f"https://www.resmigazete.gov.tr/ilanlar/eskiilanlar/{yil}/{ay}/{gun_tam}.htm",
        f"https://www.resmigazete.gov.tr/ilanlar/ilanlar/{yil}/{ay}/{gun_tam}-4.htm",
        f"https://www.resmigazete.gov.tr/ilanlar/ilanlar/{yil}/{ay}/{gun_tam}.htm",
    ]


def resmi_gazete_ilanlari_cek(tarih_dt):
    kayitlar = []
    gorulen_linkler = set()
    bulunan_sayfa = False

    for aday_url in gun_aday_urlleri(tarih_dt):
        html = sayfa_getir(aday_url)
        if not html:
            continue

        bulunan_sayfa = True
        soup = BeautifulSoup(html, "html.parser")
        base_dir = aday_url.rsplit("/", 1)[0]

        for a in soup
