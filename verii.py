import requests
from bs4 import BeautifulSoup
import time
import sqlite3
import json
from datetime import datetime

# --- 1. VERİTABANI KURULUMU ---
def veritabani_kur():
    conn = sqlite3.connect("haberler.db")
    cursor = conn.cursor()
    
    # Tarih sütunu TEXT formatında tutulacak (YYYY-MM-DD HH:MM)
    komut = """
    CREATE TABLE IF NOT EXISTS asayis_haberleri (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        baslik TEXT,
        ozet TEXT,
        icerik TEXT, 
        link TEXT UNIQUE,
        tarih TEXT,
        nlp_durumu INTEGER DEFAULT 0
    )
    """
    cursor.execute(komut)
    conn.commit()
    conn.close()

def link_var_mi(link):
    try:
        conn = sqlite3.connect("haberler.db")
        cursor = conn.cursor()
        cursor.execute("SELECT 1 FROM asayis_haberleri WHERE link = ?", (link,))
        sonuc = cursor.fetchone()
        conn.close()
        return sonuc is not None
    except:
        return False

# --- 2. KRİTİK NOKTA: GERÇEK TARİHİ BULMA FONKSİYONU ---
def tarih_bul(soup):
    """
    Haberin HTML metadatasından gerçek yayınlanma tarihini çeker.
    """
    tarih = None

    # YÖNTEM 1: Meta Etiketleri (En Güvenilir)
    # <meta property="article:published_time" content="2024-12-10T14:30:00+03:00">
    try:
        meta_date = soup.find("meta", property="article:published_time")
        if meta_date:
            raw_date = meta_date["content"]
            # Sadece YIL-AY-GÜN SAAT:DAKİKA kısmını alalım (T harfini boşluk yap)
            tarih = raw_date.split("+")[0].replace("T", " ")
            return tarih
    except: pass

    # YÖNTEM 2: JSON-LD (Google Yapısal Veri)
    try:
        scripts = soup.find_all('script', type='application/ld+json')
        for script in scripts:
            if script.string:
                data = json.loads(script.string)
                if isinstance(data, list): data = data[0]
                if 'datePublished' in data:
                    return data['datePublished'].split("+")[0].replace("T", " ")
    except: pass

    # YÖNTEM 3: Görünür Tarih (Sondakika.com özel class'ı)
    try:
        # Genelde 'tarih' veya 'date' class'ında yazar
        visible_date = soup.find("div", class_="haber_tarih") or soup.find("span", class_="tarih")
        if visible_date:
            # Örn: "10 Aralık 2024 15:30" formatını temizlemek gerekir
            return visible_date.text.strip()
    except: pass

    # HİÇBİRİ BULUNAMAZSA -> Şu anı kaydet (Mecburen)
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

def haberi_kaydet(baslik, ozet, icerik, link, gercek_tarih):
    try:
        conn = sqlite3.connect("haberler.db")
        cursor = conn.cursor()
        
        sql = "INSERT OR IGNORE INTO asayis_haberleri (baslik, ozet, icerik, link, tarih) VALUES (?, ?, ?, ?, ?)"
        cursor.execute(sql, (baslik, ozet, icerik, link, gercek_tarih))
        
        conn.commit()
        kayit = cursor.rowcount > 0
        conn.close()
        return kayit
    except Exception as e:
        print(f"DB Hatası: {e}")
        return False

# --- 3. SCRAPING DÖNGÜSÜ ---
veritabani_kur()
url = "https://www.sondakika.com/3-sayfa/"
headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/91.0.4472.124 Safari/537.36"}

try:
    print("Haber listesi çekiliyor...")
    response = requests.get(url, headers=headers)
    soup = BeautifulSoup(response.content, "html.parser")
    haber_kartlari = soup.find_all("li", class_="nws") # Class ismini kontrol et

    for kart in haber_kartlari[:50]:
        try:
            link_tag = kart.find("a")
            if not link_tag: continue
            
            link = link_tag.get("href")
            full_link = "https://www.sondakika.com" + link if not link.startswith("http") else link

            if link_var_mi(full_link):
                print(f"[MEVCUT] {full_link[-30:]}...")
                continue

            # Detay Sayfasına Git
            r = requests.get(full_link, headers=headers)
            detay_soup = BeautifulSoup(r.content, "html.parser")

            h1 = detay_soup.find("h1").text.strip()
            ozet = detay_soup.find("h2", id="spot").text.strip() if detay_soup.find("h2", id="spot") else ""
            icerik_div = detay_soup.find("div", class_="haber_metni") # Class değişebilir, kontrol et
            icerik = icerik_div.text.strip() if icerik_div else ""

            # ---> TARİHİ ÇEKİYORUZ <---
            yayin_tarihi = tarih_bul(detay_soup)

            if haberi_kaydet(h1, ozet, icerik, full_link, yayin_tarihi):
                print(f"[EKLENDİ] {yayin_tarihi} | {h1[:30]}...")
            
            time.sleep(0.5)

        except Exception as e:
            # print(f"Hata: {e}")
            pass

except Exception as e:
    print(f"Genel Hata: {e}")