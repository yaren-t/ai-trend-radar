# 1. BÖLÜM: KÜTÜPHANELER VE SARI UYARIYI GİZLEME
import os
# Terminalde çıkan sarı "Crawl4AI Cloud is live" kutusunu tamamen gizler.
os.environ["CRAWL4AI_NO_CLOUD_NOTICE"] = "1"

import re                               
import random
import asyncio                         
from datetime import datetime, timedelta  
from urllib.parse import quote_plus, urljoin 
import pandas as pd
from bs4 import BeautifulSoup           # İndirilen HTML kodunun içinden başlık, yazar, tarih ve entry'yi çekmek için
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig  # Crawl4AI tarayıcı motoru ve ayarları


# 2. BÖLÜM: SABİT AYARLAR, BEKLEME SÜRELERİ VE ARANACAK KELİMELER
DOSYA_ADI = "eksi_veri.csv"         
GUN_SINIRI = 3                    
KELIME_BASI_MAX_BASLIK = 7             
BASLIK_BASI_MAX_SAYFA = 5         

# İnsan gibi gezinme taklidi için rastgele bekleme aralıkları (saniye)
SAYFA_ARASI_BEKLEME = (2.0, 5.0)        # Aynı başlığın sayfaları veya başlıklar arasında 2 ile 5 sn arası bekler
KELIME_ARASI_BEKLEME = (3.5, 8.0)       # Bir anahtar kelimeden diğerine geçerken 3.5 ile 8 sn arası bekler

# Ekşi Sözlük başlık aramasında kullanılacak anahtar kelimeler
ARANACAK_KELIMELER =[
    "yapay zeka", "makine öğrenmesi", "derin öğrenme","prompt","chatgpt","grok","notebooklm", 
    "openai", "claude", "gemini", "midjourney", "llama", "deepseek", "cursor","sora"
]

# 3. BÖLÜM: YARDIMCI TEMİZLİK VE TARİH ÇÖZÜMLEME FONKSİYONLARI
def metin_temizle(ham_metin):
    """
    Entry içindeki alt satırları (\n) ve yan yana gelen gereksiz boşlukları
    tek bir temiz boşluğa indirir ki CSV dosyasında satırlar kaymasın.
    """
    if not ham_metin:
        return ""
    return re.sub(r"\s+", " ", ham_metin).strip()


def eksi_tarih_coz(tarih_metni):
    """
    Ekşi Sözlük tarih yazılarını ('01.12.2026 14:45' veya '25.11.2026 14:10 ~ 01.12.2026 14:45')
    karşılaştırma yapabileceğimiz Python tarih nesnesine dönüştürür.
    """
    if not tarih_metni:
        return None

    # Entry sonradan düzenlendiyse (~ işareti varsa) güncel olan sağ taraftaki tarihi baz al
    if "~" in tarih_metni:
        sol_taraf, sag_taraf = [parca.strip() for parca in tarih_metni.split("~", 1)]
        # Aynı gün düzenlendiyse sağda sadece saat yazar tarihi soldan alıp birleştir
        if len(sag_taraf) <= 5 and ":" in sag_taraf:
            gun_kismi = sol_taraf.split(" ")[0]
            hedef_tarih = f"{gun_kismi} {sag_taraf}"
        else:
            hedef_tarih = sag_taraf
    else:
        # Düzenleme yoksa doğrudan yazılı tarihi al
        hedef_tarih = tarih_metni.strip()

    # Ekşi Sözlük tarih formatlarını dene ve Python tarih objesine çevir
    for format_kalibi in ("%d.%m.%Y %H:%M", "%d.%m.%Y"):
        try:
            return datetime.strptime(hedef_tarih, format_kalibi)
        except ValueError:
            continue
    return None


def arama_sonuclarindan_basliklari_al(html, max_baslik):
    """
    Ekşi Sözlük'ün detaylı arama sonuçları sayfasından eşleşen başlıkların
    adını ve temiz URL adresini listeden tek tek çıkarır.
    """
    soup = BeautifulSoup(html, "html.parser")
    # Arama sonuçlarında başlıklar "ul.topic-list" içindeki "li a" etiketlerinde durur
    baslik_linkleri = soup.select("#content-body ul.topic-list li a") or soup.select("ul.topic-list li a")
    bulunan_basliklar = []

    for a_etiketi in baslik_linkleri:
        # Reklam veya sponsorlu başlık varsa atla
        ebeveyn_li = a_etiketi.find_parent("li")
        if ebeveyn_li and "sponsored" in (ebeveyn_li.get("class") or []):
            continue

        # Başlığın sayfa bağlantısını al; dış site linkiyse atla
        href = a_etiketi.get("href", "").strip()
        if not href or href.startswith("http"):
            continue

        # Linkin sonundaki "?a=search" gibi arama eklerini kesip temiz başlık linkini oluştur
        temiz_href = href.split("?")[0]
        tam_url = urljoin("https://eksisozluk.com", temiz_href)

        # Sadece başlık adı kalsın
        a_kopya = BeautifulSoup(str(a_etiketi), "html.parser").find("a")
        for kucuk in a_kopya.find_all("small"):
            kucuk.decompose()
        baslik_adi = metin_temizle(a_kopya.get_text())

        if baslik_adi and tam_url:
            bulunan_basliklar.append((baslik_adi, tam_url))

        # Belirlediğimiz maksimum başlık sayısına ulaştıysak dur
        if len(bulunan_basliklar) >= max_baslik:
            break

    return bulunan_basliklar


def sayfadan_entry_ayikla(html, aranan_kelime, baslik, sinir_tarih):
    """
    Bir sayfadaki tüm entry'leri en son girilenden en eskiye doğru tarar.
    Son 3 gün içindekileri listeye ekler; 3 günden eski bir entry gördüğünde işaretler ki
    kod daha eski sayfalara (sayfa - 1) boşuna geçmesin.
    """
    soup = BeautifulSoup(html, "html.parser")
    # Sayfadaki tüm entry kutularını bul
    entry_kutulari = soup.select("#entry-item-list li[data-id]")

    bulunanlar = []
    eski_entry_goruldu = False
    sayfa_bos_degil = len(entry_kutulari) > 0

    # reversed() sayesinde sayfanın en altındaki EN SON girilen entry'den başlayıp yukarı doğru gidiyoruz
    for kutu in reversed(entry_kutulari):
        # Her entry'nin kendine özel benzersiz kimlik numarasını (data-id) al
        entry_id = kutu.get("data-id", "").strip()
        if not entry_id:
            continue

        # Entry'nin sağ altındaki tarih bilgisini çek ve Python tarihine çevir
        tarih_etiketi = kutu.select_one(".entry-date")
        tarih_ham = tarih_etiketi.get_text(strip=True) if tarih_etiketi else ""
        tarih_dt = eksi_tarih_coz(tarih_ham)

        # Eğer entry'nin tarihi son 3 günden eskiyse bu entry'yi alma ve "eski tarihe ulaştık" bayrağını kaldır
        if tarih_dt and tarih_dt < sinir_tarih:
            eski_entry_goruldu = True
            continue

        # Entry metnini separator=" " ile alır (alt satırlar ve linklerin birbirine yapışmaması için)
        icerik_etiketi = kutu.select_one(".content")
        ham_icerik = icerik_etiketi.get_text(separator=" ", strip=True) if icerik_etiketi else ""
        temiz_icerik = metin_temizle(ham_icerik)

        # Sadece tek kelime veya boş link içeren 90 karakterden kısa gürültü entry'leri ele
        linksiz_metin = re.sub(r"https?://\S+", "", temiz_icerik).strip()
        if len(linksiz_metin) < 90:
            continue

        # Yazar kullanıcı adını al
        yazar = kutu.get("data-author", "").strip()
        if not yazar:
            yazar_etiketi = kutu.select_one(".entry-author")
            yazar = yazar_etiketi.get_text(strip=True) if yazar_etiketi else "bilinmiyor"

        # Temizlenen entry'yi sözlük (satır) olarak listeye ekle
        bulunanlar.append({
            "entry_id": str(entry_id),
            "aranan_kelime": aranan_kelime,
            "baslik": baslik,
            "yazar": yazar,
            "tarih": tarih_ham,
            "icerik": temiz_icerik,
            "link": f"https://eksisozluk.com/entry/{entry_id}",
        })

    return bulunanlar, eski_entry_goruldu, sayfa_bos_degil


# 4. BÖLÜM: ANA TARAMA GÖREVİ (KELİME ARAMA -> SON SAYFADAN GERİYE ENTRY ÇEKME)
async def eksi_verilerini_topla():
    # Şu anki tarih/saati ve 3 gün öncesinin sınır tarihini hesapla
    simdi = datetime.now()
    sinir_tarih = simdi - timedelta(days=GUN_SINIRI)

    # Ekşi Sözlük arama URL'sinin arka planda beklediği "YYYY-AA-GG" formatında başlangıç ve bitiş günleri
    baslangic_gunu = sinir_tarih.strftime("%Y-%m-%d")
    bitis_gunu = simdi.strftime("%Y-%m-%d")

    tum_yeni_entryler = []
    ziyaret_edilen_basliklar = set()  # Farklı kelimelerde aynı başlık çıkarsa iki kez girmemek için hafıza kümesi

    print(f"Ekşi Sözlük taraması başlıyor ({baslangic_gunu} - {bitis_gunu} arası, son {GUN_SINIRI} gün)...\n")

    # Tarayıcı görünüm ayarları: headless=True arka planda gizli pencere açar
    browser_ayar = BrowserConfig(
        headless=True,
        verbose=False
    )

    # Sayfa ziyaret ayarları: Cloudflare korumasını geçmek için insan taklidi ve 3 sn bekleme
    run_ayar = CrawlerRunConfig(
        wait_until="domcontentloaded",
        delay_before_return_html=3.0,
        simulate_user=True,
        magic=True
    )

    # Tarayıcıyı başlat
    async with AsyncWebCrawler(config=browser_ayar) as crawler:
        # Her anahtar kelimeyi tara
        for indeks, kelime in enumerate(ARANACAK_KELIMELER):
            # İlk kelimeden sonraki her kelimeye geçmeden önce rastgele bekle
            if indeks > 0:
                await asyncio.sleep(random.uniform(*KELIME_ARASI_BEKLEME))

            # Ekşi Sözlük detaylı arama URL'si:
            # SortOrder=Date -> Sonuçları "yeniden eskiye" sıralar
            # When.From / When.To -> Yalnızca son 3 günde giriş yapılan başlıkları filtreler
            arama_url = (
                f"https://eksisozluk.com/basliklar/ara?"
                f"SearchForm.Keywords={quote_plus(kelime)}"
                f"&SearchForm.Author="
                f"&SearchForm.When.From={baslangic_gunu}"
                f"&SearchForm.When.To={bitis_gunu}"
                f"&SearchForm.NiceOnly=false"
                f"&SearchForm.SortOrder=Date"
            )
            print(f"[{indeks + 1}/{len(ARANACAK_KELIMELER)}] '{kelime}' aranıyor (yeniden eskiye, {baslangic_gunu} sonrası)...")

            # Arama sayfasını aç
            arama_sonuc = await crawler.arun(url=arama_url, config=run_ayar)
            if not arama_sonuc.success or not arama_sonuc.html:
                print(f"   [HATA] '{kelime}' araması açılamadı, sonraki kelimeye geçiliyor.")
                continue

            # Cloudflare doğrulama ekranına takıldıysak bildir ve atla
            if "Just a moment" in arama_sonuc.html or "Bir dakika lütfen" in arama_sonuc.html:
                print(f"   [ENGEL] '{kelime}' aramasında Cloudflare doğrulaması çıktı, atlanıyor.")
                continue

            # Arama sonuçlarındaki başlık adlarını ve linklerini listeden çıkar
            bulunan_basliklar = arama_sonuclarindan_basliklari_al(arama_sonuc.html, KELIME_BASI_MAX_BASLIK)
            if not bulunan_basliklar:
                print(f"   Bilgi: '{kelime}' için son {GUN_SINIRI} günde aktif başlık bulunamadı.")
                continue

            print(f"   En güncel {len(bulunan_basliklar)} başlık bulundu, içleri kontrol ediliyor:")
            ardisik_bos = 0  
            # Tek bir boş başlıkta erken durmamak için art arda boş başlık sayacı
            # Bulunan her başlığın içine sırayla gir
            for baslik_adi, temel_url in bulunan_basliklar:
                # Eğer bu başlığa az önce başka bir anahtar kelimede zaten girdiysek tekrar girme
                if temel_url in ziyaret_edilen_basliklar:
                    print(f"   -> '{baslik_adi}' (Zaten tarandı, atlanıyor)")
                    continue
                ziyaret_edilen_basliklar.add(temel_url)

                # Başlığa girmeden önce insan gibi rastgele bekle
                await asyncio.sleep(random.uniform(*SAYFA_ARASI_BEKLEME))

                # Önce başlığın 1. sayfasına gidip toplam kaç sayfası olduğunu öğren
                ilk_sayfa_sonuc = await crawler.arun(url=temel_url, config=run_ayar)
                if not ilk_sayfa_sonuc.success or not ilk_sayfa_sonuc.html:
                    continue

                soup = BeautifulSoup(ilk_sayfa_sonuc.html, "html.parser")
                pager = soup.select_one(".pager")
                toplam_sayfa = int(pager["data-pagecount"]) if pager and pager.has_attr("data-pagecount") else 1

                # En son sayfadan (toplam_sayfa) başlayıp geriye doğru (-1 adımla) ilerle
                en_eski_hedef_sayfa = max(1, toplam_sayfa - BASLIK_BASI_MAX_SAYFA + 1)
                baslik_entry_sayisi = 0
                baslik_icerigi_okundu = False

                for sayfa in range(toplam_sayfa, en_eski_hedef_sayfa - 1, -1):
                    # Başlık tek sayfalıysa az önce indirdiğimiz HTML'i tekrar indirmeden doğrudan kullan
                    if sayfa == 1 and toplam_sayfa == 1:
                        sayfa_html = ilk_sayfa_sonuc.html
                    else:
                        # Önceki sayfaya geçmeden önce rastgele bekle
                        await asyncio.sleep(random.uniform(*SAYFA_ARASI_BEKLEME))
                        sayfa_url = f"{temel_url}?p={sayfa}"
                        sayfa_sonuc = await crawler.arun(url=sayfa_url, config=run_ayar)
                        if not sayfa_sonuc.success or not sayfa_sonuc.html:
                            break
                        sayfa_html = sayfa_sonuc.html

                    # Sayfadaki entry'leri en alttan en üste doğru ayrıştır
                    entryler, eski_entry_goruldu, sayfa_bos_degil = sayfadan_entry_ayikla(
                        sayfa_html, kelime, baslik_adi, sinir_tarih
                    )
                    if sayfa_bos_degil:
                        baslik_icerigi_okundu = True

                    tum_yeni_entryler.extend(entryler)
                    baslik_entry_sayisi += len(entryler)

                    # Bu sayfada 3 günden eski entry görüldüyse daha önceki sayfalara geçmeyi durdur
                    # görülmediyse döngü otomatik olarak sondan bir önceki sayfaya (sayfa - 1) geçer!
                    if eski_entry_goruldu:
                        break

                print(f"   -> '{baslik_adi}' ({toplam_sayfa} syf) | Son {GUN_SINIRI} gün: {baslik_entry_sayisi} entry")

                # Tek bir başlıkta 90 karakter üstü entry çıkmadı diye hemen durma
                # art arda 3 başlık boş gelirse daha eski başlıklara bakmadan sonraki kelimeye geç
                if baslik_icerigi_okundu and baslik_entry_sayisi == 0:
                    ardisik_bos += 1
                    if ardisik_bos >= 3:
                        print(f"   (Art arda 3 başlık {GUN_SINIRI} günden eski, '{kelime}' için daha eski başlıklara bakılmıyor.)")
                        break
                else:
                    ardisik_bos = 0


    # 5. BÖLÜM: ARTIMLI CSV KAYDI 
    if not tum_yeni_entryler:
        print(f"\nSon {GUN_SINIRI} güne ait yeni entry bulunamadı.")
        return

    df_yeni = pd.DataFrame(tum_yeni_entryler)

    # Eğer daha önceden oluşturulmuş "eksi_entryler.csv" varsa eski verileri oku ve yenilerle birleştir
    if os.path.exists(DOSYA_ADI):
        df_eski = pd.read_csv(DOSYA_ADI, sep=";", dtype={"entry_id": str}, encoding="utf-8-sig")
        df_birlesik = pd.concat([df_eski, df_yeni], ignore_index=True)
    else:
        df_birlesik = df_yeni
        # Aynı entry_id veya farklı başlığa kopyalanmış birebir aynı içerik varsa teke indir
        df_birlesik["entry_id"] = df_birlesik["entry_id"].astype(str)
        df_birlesik = df_birlesik.drop_duplicates(subset=["entry_id"], keep="last")
        df_birlesik = df_birlesik.drop_duplicates(subset=["icerik"], keep="last")

    # Excel'de Türkçe karakterlerin bozulmaması için utf-8-sig ve noktalı virgül (;) ile kaydet
    df_birlesik.to_csv(DOSYA_ADI, sep=";", index=False, encoding="utf-8-sig")

    print("\n" + "=" * 60)
    print(f"TAMAMLANDI! '{DOSYA_ADI}' dosyası güncellendi.")
    print(f"Bu çalıştırmada çekilen: {len(df_yeni)} | Dosyadaki toplam benzersiz entry: {len(df_birlesik)}")
    print("=" * 60)


# 6. BÖLÜM: PROGRAMI BAŞLATMA NOKTASI
if __name__ == "__main__":
    asyncio.run(eksi_verilerini_topla())