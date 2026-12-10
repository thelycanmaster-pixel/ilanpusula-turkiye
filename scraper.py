import os
import json
import re
from datetime import datetime, timedelta
import requests
from bs4 import BeautifulSoup


def _temiz_url(val):
    if not val:
        return ""
    s = str(val).strip().strip("[]\"'`,; ")
    idx = s.lower().find("https://", 8)
    if idx != -1:
        s = s[:idx]
    idx_http = s.lower().find("http://", 7)
    if idx_http != -1:
        s = s[:idx_http]
    return s.strip().strip("[]\"'`,; ").rstrip("/")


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


def sayfa_getir(url, timeout=15):
    try:
        resp = requests.get(url, headers=HEADERS, timeout=timeout)
        if resp.status_code != 200:
            return None
        for enc in ("windows-1254", "utf-8", "iso-8859-9"):
            try:
                resp.encoding = enc
                text = resp.text
                if "<a" in text or "{" in text or "ilan" in text.lower():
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
        print(f"[Resmi Gazete {tarih_dt.strftime('%Y-%m-%d')}] Aday sayfalara erişilemedi.")
    else:
        print(f"[Resmi Gazete {tarih_dt.strftime('%Y-%m-%d')}] Bulunan ilan: {len(kayitlar)}")

    return kayitlar


def _json_icinden_ilan_topla(obj, kaynak_adi, varsayilan_sektor, varsayilan_link, kayitlar, gorulen_linkler):
    if isinstance(obj, list):
        for item in obj:
            _json_icinden_ilan_topla(item, kaynak_adi, varsayilan_sektor, varsayilan_link, kayitlar, gorulen_linkler)
    elif isinstance(obj, dict):
        baslik = (
            obj.get("meslekAdi")
            or obj.get("ilanBasligi")
            or obj.get("title")
            or obj.get("ad")
            or obj.get("pozisyon")
        )
        kurum = (
            obj.get("isyeriUnvani")
            or obj.get("kurumAdi")
            or obj.get("company")
            or obj.get("institution")
            or ("Kamu Kurumu" if varsayilan_sektor == "kamu" else "Özel Sektör İşvereni")
        )
        sehir = obj.get("ilAdi") or obj.get("city") or obj.get("sehir") or "Türkiye Geneli"
        ilan_no = obj.get("ilanNo") or obj.get("id") or ""
        link = obj.get("url") or obj.get("applyUrl") or obj.get("link")

        if not link and ilan_no:
            link = f"{varsayilan_link}?ilanNo={ilan_no}"
        if not link:
            link = f"{varsayilan_link}#{len(kayitlar) + 1}"

        if isinstance(baslik, str) and len(baslik.strip()) >= 3 and link not in gorulen_linkler:
            gorulen_linkler.add(link)
            sektor = varsayilan_sektor
            if "kamu" in str(obj.get("isyeriTuru", "")).lower() or "kamu" in str(obj.get("sector", "")).lower():
                sektor = "kamu"

            kayitlar.append({
                "title": str(baslik).strip()[:240],
                "institution": str(kurum).strip()[:120],
                "sector": sektor,
                "source": kaynak_adi,
                "city": str(sehir).strip()[:80],
                "education": str(obj.get("ogrenimDurumu") or obj.get("education") or "Belirtilmemiş")[:80],
                "kpss": "KPSS Şartsız" if sektor == "ozel" else "Duyuruya Göre",
                "work_type": str(obj.get("calismaSekli") or "Tam Zamanlı")[:60],
                "salary": str(obj.get("ucret") or "İlan Detayında")[:80],
                "deadline": str(obj.get("sonBasvuruTarihi") or "Açık İlan")[:60],
                "date": datetime.now().strftime("%Y-%m-%d"),
                "apply_url": str(link).strip()[:400],
                "summary": f"{str(kurum).strip()} bünyesinde {kaynak_adi} üzerinden yayımlanan açık iş ilanı.",
                "requirements": json.dumps(["İlgili platformdaki güncel ilan şartlarını taşıma"], ensure_ascii=False),
                "documents": json.dumps(["Başvuru platformunda istenen özgeçmiş veya belgeler"], ensure_ascii=False),
            })

        for v in obj.values():
            if isinstance(v, (list, dict)):
                _json_icinden_ilan_topla(v, kaynak_adi, varsayilan_sektor, varsayilan_link, kayitlar, gorulen_linkler)


def iskur_ve_kamu_portallari_cek():
    kayitlar = []
    gorulen_linkler = set()
    bugun_str = datetime.now().strftime("%Y-%m-%d")

    aday_kaynaklar = [
        ("İŞKUR", "ozel", "https://esube.iskur.gov.tr/Istihdam/AcikIsIlan.aspx"),
        ("İŞKUR", "kamu", "https://esube.iskur.gov.tr/Istihdam/AcikIsIlanAra.aspx"),
        ("Kariyer Kapısı", "kamu", "https://kariyerkapisi.cbiko.gov.tr/Ilanlar"),
    ]

    for kaynak_adi, varsayilan_sektor, url in aday_kaynaklar:
        icerik = sayfa_getir(url, timeout=15)
        if not icerik:
            print(f"[{kaynak_adi}] Sayfaya erişilemedi veya zaman aşımına uğradı.")
            continue

        onceki_sayi = len(kayitlar)

        # JSON yanıt ise doğrudan ayrıştır
        try:
            parsed_json = json.loads(icerik)
            _json_icinden_ilan_topla(parsed_json, kaynak_adi, varsayilan_sektor, url, kayitlar, gorulen_linkler)
        except Exception:
            pass

        # HTML içindeki ilan satırlarını veya bağlantıları tara
        soup = BeautifulSoup(icerik, "html.parser")
        for a in soup.find_all("a"):
            metin = " ".join(a.get_text(" ", strip=True).split())
            href = (a.get("href") or "").strip()
            if not metin or len(metin) < 8 or not href:
                continue
            if any(k in metin.lower() for k in ANAHTAR_KELIMELER + ["işçi", "teknisyen", "şoför", "güvenlik", "mühendis", "hemşire", "temizlik"]):
                if href.startswith("http"):
                    tam_link = href
                elif href.startswith("/"):
                    kok = "/".join(url.split("/")[:3])
                    tam_link = f"{kok}{href}"
                else:
                    base = url.rsplit("/", 1)[0]
                    tam_link = f"{base}/{href}"

                if tam_link in gorulen_linkler:
                    continue
                gorulen_linkler.add(tam_link)

                kayitlar.append({
                    "title": metin[:240],
                    "institution": kaynak_adi if varsayilan_sektor == "ozel" else "Kamu Kurumu",
                    "sector": varsayilan_sektor,
                    "source": kaynak_adi,
                    "city": "Türkiye Geneli",
                    "education": "İlana Göre",
                    "kpss": "KPSS Şartsız" if varsayilan_sektor == "ozel" else "Duyuruya Göre",
                    "work_type": "Tam Zamanlı",
                    "salary": "İlan Detayında",
                    "deadline": "Açık İlan",
                    "date": bugun_str,
                    "apply_url": tam_link[:400],
                    "summary": f"{kaynak_adi} ({'Kurum Dışı / Özel Sektör' if varsayilan_sektor == 'ozel' else 'Kamu'}) üzerinden yakalanan ilan bağlantısı.",
                    "requirements": json.dumps(["İlgili ilan sayfasındaki başvuru şartları"], ensure_ascii=False),
                    "documents": json.dumps(["Resmi başvuru sayfasındaki belgeler"], ensure_ascii=False),
                })

        print(f"[{kaynak_adi} - {varsayilan_sektor}] Eklenen aday ilan: {len(kayitlar) - onceki_sayi}")

    return kayitlar


def supabase_aktar(kayitlar):
    if not kayitlar:
        print("Aktarılacak ilan bulunamadı.")
        return

    base_url = _temiz_url(SUPABASE_URL)
    if base_url and not base_url.startswith("http"):
        base_url = f"https://{base_url}"
    if base_url.endswith("/rest/v1"):
        base_url = base_url[:-8]

    if not base_url or not SUPABASE_KEY:
        print("SUPABASE_URL veya SUPABASE_SERVICE_KEY tanımlı değil.")
        return

    headers = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
    }

    mevcut_linkler = set()
    try:
        r_get = requests.get(
            f"{base_url}/rest/v1/ilanlar?select=apply_url",
            headers=headers,
            timeout=20,
        )
        if r_get.status_code == 200:
            for satir in r_get.json():
                if satir.get("apply_url"):
                    mevcut_linkler.add(satir["apply_url"])
        else:
            print(f"Mevcut ilan kontrolü ({r_get.status_code}): {r_get.text}")
    except Exception as e:
        print(f"Mevcut ilan kontrol hatası: {e}")
        return

    yeni_kayitlar = [k for k in kayitlar if k["apply_url"] not in mevcut_linkler]
    if not yeni_kayitlar:
        print("Yeni eklenecek ilan yok (zaten kayıtlı).")
        return

    r = requests.post(
        f"{base_url}/rest/v1/ilanlar",
        headers={**headers, "Prefer": "return=minimal"},
        json=yeni_kayitlar,
        timeout=25,
    )
    if r.status_code in (200, 201, 204):
        print(f"{len(yeni_kayitlar)} yeni ilan Supabase'e eklendi!")
    else:
        print(f"Supabase ekleme hatası ({r.status_code}): {r.text}")


if __name__ == "__main__":
    print("Çok kaynaklı bot başlatıldı...")
    tum_ilanlar = []

    for fark in range(0, 7):
        gun = datetime.now() - timedelta(days=fark)
        tum_ilanlar.extend(resmi_gazete_ilanlari_cek(gun))

    tum_ilanlar.extend(iskur_ve_kamu_portallari_cek())

    print(f"Toplam toplanan ilan sayısı: {len(tum_ilanlar)}")
    supabase_aktar(tum_ilanlar)
    print("Bot tamamlandı.")
