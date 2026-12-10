import os
import json
from datetime import datetime, timedelta
import requests
from bs4 import BeautifulSoup

SUPABASE_URL = os.environ.get("SUPABASE_URL", "").rstrip("/")
SUPABASE_KEY = os.environ.get("SUPABASE_SERVICE_KEY", "")

ANAHTAR_KELIMELER = ["alım", "personel", "memur", "işçi", "sözleşmeli", "sınav", "kadro"]

def resmi_gazete_ilanlari_cek(tarih_dt):
    yil = tarih_dt.strftime("%Y")
    ay = tarih_dt.strftime("%m")
    gun_tam = tarih_dt.strftime("%Y%m%d")
    url = f"https://www.resmigazete.gov.tr/ilanlar/eskiilanlar/{yil}/{ay}/{gun_tam}-4.htm"

    headers = {"User-Agent": "Mozilla/5.0"}
    resp = requests.get(url, headers=headers, timeout=20)
    if resp.status_code != 200:
        print(f"[{tarih_dt.strftime('%Y-%m-%d')}] Sayfa bulunamadı ({resp.status_code}): {url}")
        return []

    resp.encoding = "windows-1254"
    soup = BeautifulSoup(resp.text, "html.parser")

    kayitlar = []
    gorulen_linkler = set()

    for a in soup.find_all("a"):
        baslik = " ".join(a.get_text(" ", strip=True).split())
        href = (a.get("href") or "").strip()
        if not baslik or not href:
            continue

        if not any(k in baslik.lower() for k in ANAHTAR_KELIMELER):
            continue

        if href.startswith("http"):
            tam_link = href
        else:
            href_temiz = href.lstrip("/")
            if href_temiz.startswith("ilanlar/"):
                tam_link = f"https://www.resmigazete.gov.tr/{href_temiz}"
            else:
                tam_link = f"https://www.resmigazete.gov.tr/ilanlar/eskiilanlar/{yil}/{ay}/{href_temiz}"

        if tam_link in gorulen_linkler:
            continue
        gorulen_linkler.add(tam_link)

        parcalar = baslik.split(" ")
        kurum = " ".join(parcalar[:3]) if len(parcalar) >= 3 else baslik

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
    # Bugün ve son 2 günü tara (hafta sonu/yeni gün durumlarında boş kalmasın)
    for fark in range(0, 3):
        gun = datetime.now() - timedelta(days=fark)
        tum_ilanlar.extend(resmi_gazete_ilanlari_cek(gun))

    print(f"Toplam bulunan ilan sayısı: {len(tum_ilanlar)}")
    supabase_aktar(tum_ilanlar)
