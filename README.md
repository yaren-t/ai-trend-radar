# AI Trend Radar

Türkiye'deki yapay zekâ gündemini, geliştirici deneyimlerini ve topluluk tartışmalarını farklı dijital kaynaklardan otomatik olarak toplayan, temizleyen ve Excel uyumlu CSV veri setleri hâlinde artımlı olarak arşivleyen Python tabanlı veri toplama ve trend takip projesi.

## Özellikler ve Veri Toplama Katmanları

Proje üç bağımsız veri toplayıcı modül üzerinden haber medyasını, video topluluklarını ve sözlük tartışmalarını ayrı ayrı arşivler:

### 1. Haber Akışı Tarayıcı (`rss_analiz.py` → `ai_haberleri.csv`)
- **Kaynaklar:** Webrazzi, Technopat, ShiftDelete, DonanımHaber ve WebTekno RSS akışları (`feedparser`).
- **Filtreleme & Temizlik:** Yapay zekâ, makine öğrenmesi, LLM modelleri ve AI ajanlarını kapsayan anahtar kelime listesi regex kelime sınırları (`\b`) ile taranır. HTML etiketleri ve yayın şablonu kalıntıları temizlenir.
- **Artımlı Arşivleme:** Mevcut CSV'deki en son haber tarihini (`Europe/Istanbul`) referans alarak yalnızca yeni haberleri ekler ve `Link` sütunu üzerinden kopyaları eler.

### 2. YouTube Topluluk & Soru Madencisi (`yt_veri.py` → `yt_veri.csv`)
- **Çift Kaynaklı Tarama:** YouTube Data API v3 üzerinden takip edilen Türkçe AI kanallarının son videolarını (`playlistItems`) ve belirlenen model/araç anahtar kelimelerini (`Claude`, `DeepSeek`, `ChatGPT`, `LLM`, `Gemini`, `Cursor`, `NotebookLM`, `n8n`, `Codex`) tarar.
- **Video Ön Elemesi:** Yabancı dildeki içerikleri, eğlence/oyun/müzik kategorilerini, Shorts (`< 95 sn`) ve uzun yayınları (`> 60 dk`) yorum çekmeden eler; en az 150 izlenme ve 3 yorum barajı uygular.
- **Çok Katmanlı Spam & Kopya Koruması:** Kripto/reklam kara listesi, kısa/uzun yorumlara göre kademeli dolgu kelimesi yoğunluk eşiği (`%30` / `%45`) ve Türkçe karakter sadeleştirmeli `%75+` benzerlik kontrolü ile yüksek sinyalli kullanıcı deneyimlerini korur.

### 3. Ekşi Sözlük Kazıyıcı (`eksi_veri.py` → `eksi_veri.csv`)
- **Tarayıcı Otomasyonu:** Yerel `Crawl4AI` ve `BeautifulSoup` kullanarak belirlenen AI başlıklarını (`yapay zeka`, `claude`, `chatgpt`, `gemini`, `deepseek`, `grok`, `cursor`, `sora` vb.) son 3 gün filtresi ve yeniden eskiye sıralamayla tarar.
- **Akıllı Sayfa & Gürültü Yönetimi:** Başlıkların son sayfasından geriye doğru ilerleyerek tarih sınırına ulaştığında durur. Yalnızca link veya tek cümle içeren (`linksiz < 90 karakter`) entry'leri eler.
- **Tekilleştirme:** Hem `entry_id` hem de farklı başlıklara kopyalanan birebir aynı `icerik` kayıtlarını temizler.

---

## Veri Seti Şemaları

Tüm CSV çıktıları Türkçe karakter uyumluluğu için `UTF-8-SIG` kodlaması ve noktalı virgül (`;`) ayıracı ile kaydedilir:

| Dosya | Sütunlar | Açıklama |
| :--- | :--- | :--- |
| `ai_haberleri.csv` | `Kaynak`, `Tarih`, `Baslik`, `Ozet`, `Link` | Türkçe teknoloji yayınlarından filtrelenmiş güncel AI haberleri |
| `yt_veri.csv` | `Yorum_ID`, `Tarih`, `Kaynak_Tipi`, `Arama_Terimi`, `Video_Kanali`, `Yorum_Sahibi`, `Video_Basligi`, `Yorum`, `Begeni_Sayisi`, `Video_Linki` | Etkileşim ve spam filtrelerinden geçmiş YouTube yorumları |
| `eksi_veri.csv` | `entry_id`, `aranan_kelime`, `baslik`, `yazar`, `tarih`, `icerik`, `link` | Son 3 güne ait, 90 karakter üzeri Ekşi Sözlük entry'leri |

---

## Kurulum ve Kullanım

1. **Sanal ortamı oluşturun ve aktif edin:**
   ```bash
   python -m venv .venv
   .venv\Scripts\activate
   ```

2. **Bağımlılıkları ve Crawl4AI tarayıcı motorunu yükleyin:**
   ```bash
   pip install -r requirements.txt
   crawl4ai-setup
   ```

3. **Ortam değişkenlerini tanımlayın:**
   Proje ana dizininde `.env` dosyası oluşturup YouTube Data API v3 anahtarınızı ekleyin:
   ```env
   YOUTUBE_API_KEY=api_anahtariniz
   ```

4. **Veri toplama betiklerini çalıştırın:**
   ```bash
   python rss_analiz.py
   python yt_veri.py
   python eksi_veri.py
   ```

---

## Proje Yapısı

```text
ai-trend-radar/
├── rss_analiz.py       # Türkçe teknoloji sitelerinden AI haberlerini çeken ve temizleyen betik
├── yt_veri.py          # YouTube Data API v3 ile AI video yorumlarını ve sorularını toplayan betik
├── eksi_veri.py        # Crawl4AI tabanlı Ekşi Sözlük entry kazıyıcı betik
├── ai_haberleri.csv    # Çekilen ve temizlenen haberlerin tutulduğu arşiv dosyası
├── yt_veri.csv         # Filtrelenmiş YouTube topluluk yorumlarının tutulduğu arşiv dosyası
├── eksi_veri.csv       # Filtrelenmiş Ekşi Sözlük entry'lerinin tutulduğu arşiv dosyası
├── requirements.txt    # Sabitlenmiş Python kütüphane sürümleri
├── .gitignore          # .env ve sanal ortam (.venv) dosyalarını hariç tutar
└── README.md           # Proje dokümantasyonu
```

---
