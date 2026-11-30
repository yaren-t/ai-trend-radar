# AI Trend Radar

Türkçe teknoloji yayınlarının RSS akışlarını ve YouTube'daki yapay zekâ içeriklerinin topluluk yorumlarını tarayarak Yapay Zeka (AI) gündemini, kullanıcı sorularını ve deneyimlerini otomatik olarak filtreleyen, temizleyen ve arşivleyen Python tabanlı veri toplama ve trend takip aracı.

## Özellikler

- **Çoklu Kaynak Haber Tarama (`rss_analiz.py`):** Webrazzi, Technopat, ShiftDelete, DonanımHaber ve WebTekno RSS akışlarından yalnızca yapay zekâ, makine öğrenmesi, LLM modelleri ve AI ajanları ile ilgili haberleri kelime sınırları (`\b`) ile yakalar ve HTML/şablon kalıntılarını temizler.
- **YouTube Topluluk ve Soru Madenciliği (`yt_veri.py`):** YouTube Data API v3 üzerinden seçili Türk AI kanallarını ve belirlenen ürün/model anahtar kelimelerini tarayarak izleyici yorumlarını ve teknik soruları toplar.
- **Çok Katmanlı Spam ve Kalite Filtreleme:**
  - Yabancı dildeki videoları, eğlence/oyun kategorilerini, Shorts (`<90 sn`) ve uzun yayınları (`>60 dk`) yorum çekmeden eler.
  - Kripto/bot spam kara listesi, iki kademeli dolgu kelimesi yoğunluk kontrolü ve Türkçe harf sadeleştirmeli `%75+` benzerlik kopya koruması ile gürültüyü ayıklar.
  - Günlük API kota sınırını anlık takip ederek güvenli çalışır.
- **Artımlı Arşivleme ve Excel Uyumlu Çıktı:** Hem `ai_haberleri.csv` hem de `yt_yorumlar.csv` dosyalarında mevcut kayıtları kontrol ederek yalnızca yeni içerikleri ekler; Türkçe karakter sorununu önlemek için `UTF-8-SIG` kodlaması ve `;` ayıracı ile doğrudan Excel'de sorunsuz açılan çıktılar üretir.

## Kurulum ve Kullanım

1. Gerekli kütüphaneleri yükleyin:
   ```bash
   pip install -r requirements.txt
   ```

2. Ana dizinde `.env` dosyası oluşturup YouTube Data API v3 anahtarınızı ekleyin:
   ```env
   YOUTUBE_API_KEY=api_anahtariniz
   ```

## Proje Yapısı

```text
ai-trend-radar/
├── rss_analiz.py       # Türkçe teknoloji sitelerinden AI haberlerini çeken ve temizleyen betik
├── yt_veri.py          # YouTube Data API v3 ile AI video yorumlarını ve sorularını toplayan betik
├── ai_haberleri.csv    # Çekilen ve temizlenen haberlerin tutulduğu arşiv dosyası
├── yt_yorumlar.csv     # Filtrelenmiş YouTube topluluk yorumlarının tutulduğu arşiv dosyası
├── requirements.txt    # Gerekli Python kütüphaneleri
├── .gitignore          # .env ve sanal ortam (.venv) dosyalarını hariç tutar
└── README.md           # Proje dokümantasyonu
```
