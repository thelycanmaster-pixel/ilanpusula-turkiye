import os
import json
from datetime import datetime, timedelta
import requests
from bs4 import BeautifulSoup

SUPABASE_URL = os.environ.get("SUPABASE_URL", "").rstrip("/")
SUPABASE_KEY = os.environ.get("SUPABASE_SERVICE_KEY", "")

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
        resp = requests.get(url, headers=HEADERS, timeout=20)
        if resp.status_code != 200:
            return None
        for enc in ("windows-1254", "utf-8", "iso-8859-9"):
            try:
                resp.encoding = enc
                text = resp.text
                if "Resmî Gazete" in text or "İlan" in text or "<a" in text:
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
    yil = tarih_dt.strftime("%Y")
    ay = tarih_dt.strftime("%m")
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

        for a in soup.find_all("a"):
            baslik = " ".join(a.get_text(" ", strip=True).split())
            href = (a.get("href") or "").strip()
            if not baslik or len(baslik) < 8 or not href:
                continue

            if not any(k in baslik.lower() for k in ANAHTAR_KELIMELER):
                continue

            if href.startswith("http"):
                tam_link = href
            elif href.startswith("/"):
                tam_link = f"https://www.resmigazete.gov.tr{href}"
            else:
                tam_link = f"{base_dir}/{href}"

            if tam_link in gorulen_linkler:
                continue
            gorulen_linkler.add(tam_link)

            parcalar = baslik.split(" ")
            kurum = " ".join(parcalar[:4]) if len(parcalar) >= 4 else baslik

            kayitlar.append({
                "title": baslik[:240],
                "institution": kurum[:120],
                "sector": "kamu",
                "source": "Resmi Gazete",
                "city": "Türkiye Geneli",
                "education": "Duyuruya Göre",
                "kpss": "Duyuruya Göre",
                "work_type": "Tam Zamanlı",
                "salary": "Resmi Duyuruda",
                "deadline": "Duyuru Takvimine Göre",
                "date": tarih_dt.strftime("%Y-%m-%d"),
                "apply_url": tam_link,
                "summary": f"{kurum} tarafından Resmî Gazete'de yayımlanan güncel personel alım ilanı.",
                "requirements": json.dumps(["Resmî Gazete ilan metnindeki genel ve özel şartları taşıma"], ensure_ascii=False),
                "documents": json.dumps(["Başvuru dilekçesi ve ilanda belirtilen belgeler"], ensure_ascii=False),
            })

    if not bulunan_sayfa:
        print(f"[{tarih_dt.strftime('%Y-%m-%d')}] Aday ilan sayfalarına erişilemedi.")
    else:
        print(f"[{tarih_dt.strftime('%Y-%m-%d')}] Bulunan ilan: {len(kayitlar)}")

    return kayitlar

def supabase_aktar(kayitlar):
    if not kayitlar:
        print("Aktarılacak ilan bulunamadı.")
        return

    if not SUPABASE_URL or not SUPABASE_KEY:
        print("SUPABASE_URL veya SUPABASE_SERVICE_KEY tanımlı değil.")
        return

    endpoint = f"{SUPABASE_URL}/rest/v1/ilanlar?on_conflict=apply_url"
    headers = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
        "Prefer": "resolution=merge-duplicates,return=minimal",
    }

    r = requests.post(endpoint, headers=headers, json=kayitlar, timeout=25)
    if r.status_code in (200, 201, 204):
        print(f"{len(kayitlar)} ilan Supabase ile senkronize edildi.")
    else:
        print(f"Supabase hatası ({r.status_code}): {r.text}")

if __name__ == "__main__":
    tum_ilanlar = []
    for fark in range(0, 7):
        gun = datetime.now() - timedelta(days=fark)
        tum_ilanlar.extend(resmi_gazete_ilanlari_cek(gun))

    print(f"Toplam bulunan ilan sayısı: {len(tum_ilanlar)}")
    supabase_aktar(tum_ilanlar)
