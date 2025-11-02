# Pembe Stok Takip - GitHub Repo

**Kısa:** Masaüstü stok takibi uygulaması (Zara, Bershka, Pull&Bear, Stradivarius). Kullanıcıların kendi bilgisayarında çalıştırabilecekleri şekilde paketlenmiştir. Tray, çoklu ürün, beden filtresi, sesli alarm, kaydet/yükle özellikleri var.

## Uyarı - Yasal

Bu araç **kişisel kullanım** için hazırlanmıştır. Markaların kullanım koşullarını ihlal eden toplu paylaşım / merkezi servis / ticari kullanım yasal risk taşır. Rehberlik bölümünde önerilen sorumlulukları uygula. (Detay: README altında "Legal" kısmı.)

## Gereksinimler

- Python 3.10+ (tercih: 3.11)
- Windows / macOS / Linux
- İnternet bağlantısı (ürün API'larına erişim için)

## Kurulum (geliştirici / kullanıcı)

1. Repo klonla / zip aç:

   ```bash
   git clone <repo-url>
   cd stock-tracker
   ```

2. Virtualenv oluştur (önerilen):

   ```bash
   python -m venv venv
   source venv/bin/activate   # Linux/mac
   venv\Scripts\activate      # Windows
   ```

3. Gereksinimleri yükle:

   ```bash
   pip install -r requirements.txt
   ```

4. Uygulamayı çalıştır:

   **Windows - Kolay Yol (Önerilen):**
   - `ÇALIŞTIR.bat` dosyasına çift tıklayın
   
   **Windows - PowerShell:**
   ```powershell
   cd stock-tracker
   .\venv\Scripts\Activate.ps1
   python stock_tracker.py
   ```
   
   **Windows - CMD:**
   ```cmd
   cd stock-tracker
   venv\Scripts\activate.bat
   python stock_tracker.py
   ```

## Kullanım

1. URL alanına Zara / Bershka / Pull&Bear / Stradivarius ürün linki yapıştır.
2. "Listeye Ekle" -> etiket ver, beden seç (opsiyonel).
3. Uygulama arka planda tray'de çalışır. Stok gelince bildirim ve (opsiyonel) sesli alarm verir.
4. Kaydet ile products.json dosyasına kaydedip daha sonra Yükle ile tekrar içe aktarabilirsin.
