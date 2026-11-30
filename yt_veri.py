import os
import re
import csv
from datetime import datetime, timedelta, timezone
import pandas as pd
from dotenv import load_dotenv
from googleapiclient.discovery import build


# --- 1. TEMEL AYARLAR VE GÜVENLİK LİMİTLERİ ---
load_dotenv()
API_KEY = os.getenv("YOUTUBE_API_KEY")

if not API_KEY:
    raise ValueError("HATA: .env dosyasında YOUTUBE_API_KEY bulunamadı!")

youtube = build("youtube", "v3", developerKey=API_KEY)

KOTA_LIMITI = 8500        # Günlük 10.000 kotanın dolmaması için emniyet freni
HEDEF_TEMIZ_YORUM = 350    # Filtreden geçen 50 yeni temiz yorum toplanınca durur **(GEÇİCİ 100 YORUM DENEME AMAÇLI)**
GUN_SAYISI = 3
MIN_SURE_SANIYE = 95      # 1.5 dakikadan kısa videoları eler
MAX_SURE_SANIYE = 3600    # 1 saatten uzun videoları (uzun podcast ve sohbet yayınları) eler         

harcanan_kota = 0

# 1. Kaynak: Takip etmek istediğin Türk AI kanallarının ID'leri
TAKIP_EDILECEK_KANALLAR = ["UCHnYG8F-N7mhzFrJ22iEdJg",   #Avenox
                           "UCVBX2n_5egE9XuJL8NUS0Xg",   #Yusuf İpek 
                           "UCjqBDWOKvQGFlHkQzAPfuGQ",   #Ezgi Turalı
                           "UCDTSUkdlbcgEU-IGH_mHgmw",   #Berbar Bilim
                           "UCL1Rp1QrhuRhl-sjP5KYwhw"    #Can Değer
                           ]   

# 2. Kaynak: YouTube genelinde aranacak anahtar kelimeler (KELİME LİSTESİ DENEME AMAÇLI KISALTILDI)
ARAMA_KELIMELERI = [
    "Claude",
    "DeepSeek",
    "ChatGPT",
    "LLM",
    "Gemini",
    "Cursor",
    "NotebookLM",
    "n8n",
    "Codex"
]

# Yabancı videoları elemek için kullanılacak Türkçe kelime ipuçları (Türkçe harf içermeyen başlıklar için)
TURKCE_IPUCLARI = {
    "ve", "ile", "icin", "için", "nasil", "nasıl", "nedir", "yeni",
    "ucretsiz", "ücretsiz", "yapay", "zeka", "kullanimi", "kullanımı",
    "inceleme", "rehberi", "neden", "artik", "artık", "cok", "çok",
    "bir", "bu", "ne", "olarak", "hakkinda", "hakkında", "turkce",
    "türkçe", "egitim", "eğitim", "dersleri", "ozellikleri", "özellikleri"
}

# 1. Katman Spam Filtresi (Kara Liste): Geçtiği an yorumu doğrudan siler
KARA_LISTE = {
    "airdrop", "binance", "kripto", "coin", "pump", "sinyal",
    "pasif gelir", "dolar kazan", "çekiliş","abone olana", 
    "karşılıklı", "takipçi", "link bioda", "telegram", "whatsapp"
}

# Türkçe karakterleri ASCII karşılıklarına çevirir (klavye farklarını yakalamak için)
TR_HARF_CEVIRI = str.maketrans("çğıİöşüÇĞÖŞÜ", "cgiiosuCGOSU")

# 2. Katman Spam Filtresi: Tek başına bilgi taşımayan övgü kelimeleri
DOLGU_KELIMELERI = {
    "aynen", "katiliyorum", "ilk", "yorum", "eline", "ellerine", "emegine", "emeklerine",
    "saglik", "tesekkurler", "tesekkur", "sagol", "sagolun", "sagolasin", "sag", "ol",
    "super", "harika", "harikasin", "harikasiniz", "mukemmel", "muhtesem", "olaganustu",
    "efsane", "bomba", "kral", "kralsin", "kralim", "kraaall", "hocam", "ustad", "ustam",
    "basarilar", "basarilarinin", "devam", "devamini", "bekliyoruz", "beklerim", "bekleniyor",
    "abone", "aboneniz", "oldum", "olun", "begendim", "begen", "bildirim",
    "guzel", "cok", "iyi", "video", "videon", "videona", "videosu", "videolar", "videolarin", "videolarinizi", "videoydu",
    "kanal", "kanali", "kanalinda", "anlatim", "anlatiyorsun", "sunum", "olmus",
    "faydali", "yararli", "bilgilendirici", "ogretici", "aydinlatici", "verimli", "uretken",
    "selam", "selamlar", "merhaba", "varolun", "iyiki", "varsiniz", "razi", "emanet",
    "abi", "abim", "kardesim", "dostum", "baskan", "reis", "bro", "kanka", "canim", "efendim",
    "eyvallah", "helal", "buyuksun", "adamsin", "kalite", "kaliteli", "degerli", "saygilarimla",
    "icerik", "icerikler", "yayin", "yayinlar", "bolum", "bolumu", "seri", "serisi", "serisine",
    "izliyorum", "izledim", "izlemeye", "izleycegim", "takipteyim", "takip", "kalp", "kalbini",
    "bereket", "omrune", "seviliyorsun", "seviyoruz", "takdir", "kattin", "twitterdan", "geldik",
    "saat", "saati", "saatte", "saatleri", "saatlerde", "erkencisin", "aktifsin",
    "karakter", "animasyon", "kurgu", "produksiyon", "sponsor", "reklam", "reklami", "kupon"
}

# Eğlence/magazin kategorilerindeki videolar elenir
YASAKLI_KATEGORILER = {
    "24",  # Eğlence (TikTok derlemeleri, fenomen videoları)
    "23",  # Komedi / Skeç
    "20",  # Oyun
    "10",  # Müzik
    "17"   # Spor
}

tarih_siniri_dt = datetime.now(timezone.utc) - timedelta(days=GUN_SAYISI)
tarih_siniri = tarih_siniri_dt.strftime("%Y-%m-%dT%H:%M:%SZ")


# --- 2. KOTA KONTROLÜ ---
def api_istegi_yap(istek, birim_maliyet):
    """Tüm YouTube API isteklerini kota sınırını denetleyerek çalıştırır."""
    global harcanan_kota

    if harcanan_kota + birim_maliyet > KOTA_LIMITI:
        raise RuntimeError("KOTA_LIMITI_ASILDI")

    try:
        response = istek.execute()
        harcanan_kota += birim_maliyet
        return response
    except Exception as e:
        print(f"      [!] API Uyarısı: {e}")
        return {}


# --- 3. DİL KONTROLÜ, METİN TEMİZLİĞİ VE SPAM FİLTRESİ ---
def turkce_video_mu(snippet):
    """
    Videonun gerçekten Türkçe olup olmadığını denetler.
    İngilizce veya diğer dillerdeki videoları yorum çekmeden önce eler.
    """
    ses_dili = snippet.get("defaultAudioLanguage", "").lower()
    varsayilan_dil = snippet.get("defaultLanguage", "").lower()

    # İçerik üreticisi videonun dilini açıkça Türkçe dışı bir dil seçtiyse doğrudan ele
    if ses_dili and not ses_dili.startswith("tr"):
        return False
    if varsayilan_dil and not varsayilan_dil.startswith("tr"):
        return False
    if ses_dili.startswith("tr") or varsayilan_dil.startswith("tr"):
        return True

    # Dil etiketi girilmemişse başlık ve açıklamanın ilk 300 karakterini kontrol et
    metin = f"{snippet.get('title', '')} {snippet.get('description', '')[:300]}"

    # 1. Kontrol: Türkçe'ye özgü harflerden biri geçiyorsa kesin Türkçedir
    if any(harf in metin for harf in "çğıİöşüÇĞÖŞÜ"):
        return True

    # 2. Kontrol: Türkçe harf içermeyen başlıklar için kelime kontrolü
    kelimeler = set(re.sub(r"[^\w\s]", "", metin.lower()).split())
    return bool(kelimeler & TURKCE_IPUCLARI)


def metin_temizle(text):
    """Yorum metnindeki web linklerini, @etiketleri, #hashtagleri ve fazla boşlukları temizler."""
    text = re.sub(r"http\S+|www\S+|https\S+", "", text, flags=re.MULTILINE)
    text = re.sub(r"@\w+|#\w+", "", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()

def spam_mi(text):
    """Yorumun analize değer olup olmadığını denetler (True = ele, False = kaydet)."""
    temiz_metin = metin_temizle(text).lower()
    if not temiz_metin:
        return True

    if any(yasak in temiz_metin for yasak in KARA_LISTE):
        return True

    # Türkçe karakterleri sadeleştirerek klavye farkı olmadan kelime analizi yapar
    sade_metin = temiz_metin.translate(TR_HARF_CEVIRI)
    sadece_kelimeler = re.sub(r"[^\w\s]", "", sade_metin).split()
    toplam_kelime = len(sadece_kelimeler)

    if toplam_kelime < 4:
        return True

    spam_sayisi = sum(1 for k in sadece_kelimeler if k in DOLGU_KELIMELERI)
    dolgu_orani = spam_sayisi / toplam_kelime

    # Kısa yorumlarda (<= 12 kelime) %30+ dolgu varsa ele; uzun deneyimlerde %45+ eşiği uygula
    if toplam_kelime <= 12:
        return dolgu_orani >= 0.30
    return dolgu_orani >= 0.45

def sureyi_saniyeye_cevir(iso_sure):
    """YouTube API'nin ISO 8601 formatındaki süresini (örn. PT1H15M30S) saniyeye çevirir."""
    eslesme = re.match(r"^P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$", iso_sure or "")
    if not eslesme:
        return 0
    gun, saat, dakika, saniye = [int(x) if x else 0 for x in eslesme.groups()]
    return gun * 86400 + saat * 3600 + dakika * 60 + saniye

# --- 4. VİDEO İSTATİSTİKLERİ VE YORUM ÇEKME FONKSİYONLARI ---
def video_istatistiklerini_al(video_id_listesi):
    """
    Aday videoların dilini, izlenme ve yorum sayılarını 50'şerli paketler halinde sorgular.
    Türkçe olmayan videoları burada tespit edip eler.
    """
    stats_dict = {}

    for i in range(0, len(video_id_listesi), 50):
        grup = video_id_listesi[i:i + 50]
        request = youtube.videos().list(part="statistics,snippet,contentDetails", id=",".join(grup))
        response = api_istegi_yap(request, 1)  # 50 video için yalnızca 1 birim kota

        for item in response.get("items", []):
            snippet = item["snippet"]

            # Yabancı dildeki videoları daha en başta dışarıda bırakır
            if not turkce_video_mu(snippet):
                continue
            # Eğlence, komedi, oyun gibi alakasız kategorileri yorum çekmeden eler
            if snippet.get("categoryId") in YASAKLI_KATEGORILER:
                continue
            # 1 dakikadan kısa (Shorts) ve 1 saatten uzun (podcast/sohbet) videoları yorum çekmeden eler
            sure_sn = sureyi_saniyeye_cevir(item.get("contentDetails", {}).get("duration", ""))
            if not (MIN_SURE_SANIYE <= sure_sn <= MAX_SURE_SANIYE):
                continue

            stats_dict[item["id"]] = {
                "izlenme": int(item["statistics"].get("viewCount", 0)),
                "yorum_sayisi": int(item["statistics"].get("commentCount", 0)),
                "kanal_id": snippet["channelId"],
                "kanal_adi": snippet["channelTitle"],
                "video_basligi": snippet["title"]
            }
    return stats_dict


def yorumlari_cek(video_id, hedef_yorum_sayisi):
    """Videonun en çok etkileşim alan ana yorumlarını Türkiye saatiyle (UTC+3) çeker."""
    yorumlar = []
    request = youtube.commentThreads().list(
        part="snippet",
        videoId=video_id,
        maxResults=min(100, hedef_yorum_sayisi),
        order="relevance",
        textFormat="plainText"
    )

    while request and len(yorumlar) < hedef_yorum_sayisi:
        response = api_istegi_yap(request, 1)
        if not response:
            break

        for item in response.get("items", []):
            yorum = item["snippet"]["topLevelComment"]["snippet"]
            temiz_yorum = metin_temizle(yorum["textDisplay"])

            utc_zaman = datetime.fromisoformat(yorum["publishedAt"].replace("Z", "+00:00"))
            tr_zaman = (utc_zaman + timedelta(hours=3)).strftime("%Y-%m-%d %H:%M:%S")

            yorumlar.append({
                "Yorum_ID": item["id"],
                "Tarih": tr_zaman,
                "Yorum_Sahibi": yorum.get("authorDisplayName", ""),
                "Yorum_Sahibi_ID": yorum.get("authorChannelId", {}).get("value", ""),
                "Yorum": temiz_yorum,
                "Begeni_Sayisi": int(yorum.get("likeCount", 0))
            })

        if len(yorumlar) >= hedef_yorum_sayisi:
            break

        request = youtube.commentThreads().list_next(request, response)

    return yorumlar[:hedef_yorum_sayisi]


# --- 5. ANA YÖNETİCİ AKIŞI ---

def kopya_yorum_mu(yeni_yorum, mevcut_yorumlar, esik=0.75):
    """Türkçe karakter, noktalama ve boşluk farklarından etkilenmeden ortak kelime oranıyla (%75+) kopyaları yakalar."""
    # Türkçe harfleri sadeleştirir, noktalama ve sayıları temizleyip kelimeleri küme yapar
    yeni_temiz = yeni_yorum.translate(TR_HARF_CEVIRI).lower()
    yeni_kelimeler = set(re.sub(r"[^\w\s]|\d+", " ", yeni_temiz).split())
    if len(yeni_kelimeler) < 4:
        return False

    for eski in mevcut_yorumlar:
        eski_temiz = eski.translate(TR_HARF_CEVIRI).lower()
        eski_kelimeler = set(re.sub(r"[^\w\s]|\d+", " ", eski_temiz).split())
        if len(eski_kelimeler) < 4:
            continue

        # İki yorumdaki ortak kelimelerin, kısa olan yoruma oranını hesaplar
        ortak_sayi = len(yeni_kelimeler & eski_kelimeler)
        benzerlik = ortak_sayi / min(len(yeni_kelimeler), len(eski_kelimeler))

        if benzerlik >= esik:
            return True
    return False

def main():
    global harcanan_kota
    print(f"--- YOUTUBE VERİ ÇEKİMİ BAŞLIYOR (Son {GUN_SAYISI} Gün | Yalnızca Türkçe) ---")
    print(f"Kota Limiti: {KOTA_LIMITI} | Hedef Temiz Yorum: {HEDEF_TEMIZ_YORUM}\n")

    bulunan_videolar = {}
    nihai_veri = []
    # Hem eski CSV'deki hem bu turdaki yorumları kıyaslamak için kontrol havuzu
    kontrol_havuzu = []
    eski_video_idler = set()
    
    if os.path.exists("yt_yorumlar.csv"):
        eski_kontrol = pd.read_csv("yt_yorumlar.csv", sep=";")
        kontrol_havuzu = eski_kontrol["Yorum"].dropna().astype(str).str.lower().str.strip().tolist()
        # Daha önce yorum çekilen video ID'lerini linklerden ayıklar
        eski_video_idler.update(
            eski_kontrol["Video_Linki"].dropna().astype(str).str.split("v=").str[-1].str.strip().tolist()
        )

    try:
        # 5.1. ADIM: Takip Edilen Kanalların Son Videolarını Çekme
        for kanal_id in TAKIP_EDILECEK_KANALLAR:
            if not kanal_id.startswith("UC") or len(kanal_id) != 24:
                print(f"[!] Geçersiz Kanal ID atlandı: {kanal_id}")
                continue

            uploads_id = "UU" + kanal_id[2:]
            print(f"Kanal taranıyor: {kanal_id} | Kota: {harcanan_kota}")
            request = youtube.playlistItems().list(
                part="snippet", playlistId=uploads_id, maxResults=15
            )
            response = api_istegi_yap(request, 1)

            # Kanaldaki son videoları tek tek kontrol eder
            for item in response.get("items", []):
                yayin_tarihi = item["snippet"]["publishedAt"]

                # Sadece son 3 gün (GUN_SAYISI) içinde yüklenen videoları dikkate alır
                if yayin_tarihi >= tarih_siniri:
                    # SADECE video başlığını küçük harfe çevirir
                    baslik = item["snippet"].get("title", "").lower()

                    # Ana arama kelimelerine ek olarak temel AI/model kelimelerini de tek listede birleştirir
                    kanal_anahtar_kelimeler = [k.lower() for k in ARAMA_KELIMELERI] + [
                        "ai", "model", "modeli", "gpt", "opus", "ajan", "agent","yapay zeka","yapay zekâ"
                    ]

                    # Başlıkta bu kelimelerden en az biri geçiyorsa videoyu yorum çekilecek havuza ekler
                    if any(kelime in baslik for kelime in kanal_anahtar_kelimeler):
                        vid_id = item["snippet"]["resourceId"]["videoId"]
                        bulunan_videolar[vid_id] = {"kaynak": "Takip_Kanali", "terim": "Kanal Takibi"}

        # 5.2. ADIM: Anahtar Kelimelerle Video Arama (Tek seferde maksimum 50 aday video alır)
        for kelime in ARAMA_KELIMELERI:
            print(f"Arama yapılıyor: '{kelime}' | Kota: {harcanan_kota}")
            request = youtube.search().list(
                part="id",
                q=kelime,
                type="video",
                relevanceLanguage="tr",        # Türkçe sonuçlara öncelik verir
                regionCode="TR",               # Türkiye bölgesini hedefler
                publishedAfter=tarih_siniri,   # Yalnızca son 3 günün videolarını getirir
                maxResults=50                  # Tek aramada alınabilecek maksimum video
            )
            response = api_istegi_yap(request, 100)

            for item in response.get("items", []):
                vid_id = item["id"]["videoId"]
                if vid_id not in bulunan_videolar:
                    bulunan_videolar[vid_id] = {"kaynak": "Arama", "terim": kelime}

        print(f"\nToplam {len(bulunan_videolar)} tekil aday video bulundu. Türkçe dil ve istatistik filtresi uygulanıyor...")

        # 5.3. ADIM: Dil Filtresi + 300 İzlenme / 6 Yorum Barajı
        stats = video_istatistiklerini_al(list(bulunan_videolar.keys()))
        terim_gruplari = {}

        for vid_id, detay in stats.items():
            if vid_id in eski_video_idler:
                continue

            if detay["izlenme"] >= 150 and detay["yorum_sayisi"] >= 3:
                terim = bulunan_videolar[vid_id]["terim"]
                terim_gruplari.setdefault(terim, []).append({
                    "video_id": vid_id,
                    "kanal_id": detay["kanal_id"],
                    "izlenme": detay["izlenme"],
                    "yorum_sayisi": detay["yorum_sayisi"],
                    "kanal_adi": detay["kanal_adi"],
                    "video_basligi": detay["video_basligi"],
                    "kaynak": bulunan_videolar[vid_id]["kaynak"],
                    "terim": terim
                })

        for terim in terim_gruplari:
            terim_gruplari[terim].sort(key=lambda x: x["yorum_sayisi"], reverse=True)

        filtrelenmis_videolar = []
        while any(terim_gruplari.values()):
            for terim in list(terim_gruplari.keys()):
                if terim_gruplari[terim]:
                    filtrelenmis_videolar.append(terim_gruplari[terim].pop(0))

        print(f"Türkçe ve etkileşim barajını geçen video sayısı: {len(filtrelenmis_videolar)}\n")

        # 5.4. ADIM: Dinamik Formülle Yorum Çekme ve Anlık Filtreleme
        for v in filtrelenmis_videolar:
            if harcanan_kota >= KOTA_LIMITI or len(nihai_veri) >= HEDEF_TEMIZ_YORUM:
                print("\nLİMİT DOLDU! Veri çekimi durduruluyor.")
                break

            etkilesim_orani = v["yorum_sayisi"] / max(1, v["izlenme"])
            katsayi = 0.75 if etkilesim_orani > 0.02 else 0.50
            hedef = min(65, max(10, round(v["yorum_sayisi"] * katsayi)))

            print(f"Video: {v['video_basligi'][:35]}... | Hedef: {hedef} | Kota: {harcanan_kota}")
            cekilen_yorumlar = yorumlari_cek(v["video_id"], hedef)

            for y in cekilen_yorumlar:
                if len(nihai_veri) >= HEDEF_TEMIZ_YORUM:
                    break

                # 1. Kural: Video sahibinin kendi sabitlenmiş yorumunu ekleme
                if y["Yorum_Sahibi_ID"] == v["kanal_id"]:
                    continue

                # 2. Kural: Spam veya 3 kelimeden kısaysa ekleme
                if spam_mi(y["Yorum"]):
                    continue

                # 3. Kural: Daha önce eklenen bir yorumla %75 aynıysa (kopyala-yapıştır) ekleme
                if kopya_yorum_mu(y["Yorum"], kontrol_havuzu, esik=0.75):
                    continue

                kontrol_havuzu.append(y["Yorum"].lower().strip())
                nihai_veri.append({
                    "Yorum_ID": y["Yorum_ID"],
                    "Tarih": y["Tarih"],
                    "Kaynak_Tipi": v["kaynak"],
                    "Arama_Terimi": v["terim"],
                    "Video_Kanali": v["kanal_adi"],   # Video sahibi kanalın adı
                    "Yorum_Sahibi": y["Yorum_Sahibi"], # Yorumu yazan kullanıcının adı
                    "Video_Basligi": v["video_basligi"],
                    "Yorum": y["Yorum"],
                    "Begeni_Sayisi": y["Begeni_Sayisi"],
                    "Video_Linki": f"https://youtube.com/watch?v={v['video_id']}"
                })

    except RuntimeError as e:
        if str(e) == "KOTA_LIMITI_ASILDI":
            print("\nKRİTİK: Kota limiti (9000) aşılacaktı, istek engellendi!")
        else:
            print(f"\nBeklenmeyen hata: {e}")
    except Exception as e:
        print(f"\nBeklenmeyen hata: {e}")

    finally:
        print(f"\n--- KAYIT İŞLEMİ (Toplam Harcanan Kota: {harcanan_kota}) ---")
        if nihai_veri:
            yeni_df = pd.DataFrame(nihai_veri)
            dosya_adi = "yt_yorumlar.csv"

            if os.path.exists(dosya_adi):
                eski_df = pd.read_csv(dosya_adi, sep=";")
                birlesik_df = pd.concat([eski_df, yeni_df], ignore_index=True)
                birlesik_df = birlesik_df.drop_duplicates(subset=["Yorum_ID"], keep="first")
            else:
                birlesik_df = yeni_df.drop_duplicates(subset=["Yorum_ID"], keep="first")

            birlesik_df.to_csv(dosya_adi, index=False, encoding="utf-8-sig", sep=";", quoting=csv.QUOTE_ALL)
            print(f"BAŞARILI: Bu turda {len(yeni_df)} temiz yorum toplandı. Toplam kayıt: {len(birlesik_df)} ('{dosya_adi}')")
        else:
            print("Kaydedilecek yeni yorum bulunamadı.")


if __name__ == "__main__":
    main()