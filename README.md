# ChromaSense V2.1

ChromaSense, siyah beyaz fotoğrafları bilgisayarınızda renklendirir. Üç modelin sonuçlarını karşılaştırabilir, fotoğrafa renk ipuçları ekleyebilir ve sonucu orijinal boyutunda PNG olarak indirebilirsiniz.

**Hızlı başlangıç** — [Projeyi ZIP olarak indirin](https://github.com/yigitataa/ChromaSense/archive/refs/heads/main.zip), tamamını bir klasöre çıkarın ve işletim sisteminize uygun başlatıcıyı açın.

| Sistem | Önerilen Python | Çift tıklanacak dosya |
| --- | --- | --- |
| Windows x64 | Python 3.12, 64 bit | `Windows_Baslat.bat` |
| Apple Silicon Mac (M serisi) | Python 3.12, ARM64 | `Mac_Baslat.command` |

## 1. Kurulum

1. Bilgisayarınızda uygun Python sürümü yoksa [Python indirme sayfasından](https://www.python.org/downloads/) kurun. Windows’ta kurulum sırasında sunuluyorsa **Add Python to PATH** seçeneğini işaretleyin.
2. ZIP’ten çıkardığınız klasörü açın. İki başlatıcı ve `Uygulama` klasörü yan yana durmalı. Dosyaları arşivin içinden çalıştırmayın.
3. Tablodaki başlatıcıya çift tıklayın. **İlk açılışta internet bağlantısı gerekir.** Başlatıcı `Uygulama/.venv` içinde ayrı bir Python ortamı oluşturur ve bağımlılıkları kurar. Bu işlem birkaç dakika sürebilir.
4. Terminalde **ChromaSense hazır** mesajını bekleyin. Tarayıcı otomatik açılmazsa [http://127.0.0.1:8792](http://127.0.0.1:8792) adresine gidin.

Çalışırken terminal penceresini açık tutun. Sunucuyu durdurmak için o pencerede **Ctrl+C** tuşlarına basın. Sonraki açılışlarda aynı başlatıcıyı kullanın.

Eğitilmiş üç model ve derlenmiş React arayüzü bu depoda bulunur. Node.js, Google Colab, ayrı bir ekran kartı veya eğitim verisi gerekmez. Kurulum tamamlandıktan sonra uygulama çevrimdışı çalışabilir. Fotoğraflar yerel FastAPI sunucusunda işlenir.

## 2. İlk fotoğrafınızı renklendirin

1. **Stüdyo** sekmesinde **Tilki** örneğini seçin veya kendi fotoğrafınızı yükleyin.
2. **EfficientNetB3 + Attention (C)** ile başlayın. Ayırıcıyı sürükleyerek gri girdiyi ve tahmini karşılaştırın.
3. **Karşılaştır** sekmesinde aynı fotoğrafı CNN Autoencoder (A), U-Net (B) ve C ile inceleyin.
4. Stüdyoya dönün. **Renk ipuçları** altında bir renk seçip fotoğrafta ilgili nesnenin içine tıklayın. En fazla 10 nokta ekleyebilirsiniz.
5. **Bölge uyumu** ile komşu alanlardaki renk geçişlerini, **Doygunluk** ile renk yoğunluğunu ayarlayın. Bölge uyumu yüzdesine tıklayarak etkiyi kapatıp yeniden açabilirsiniz. **Fark eşiği** 20 ile başlar. Taşma varsa düşürün. Renkli asıl varsa ΔE00, siyah beyazda parlaklık ve doku farkı kullanılır. İpucu etkisi gölgelerde ve parlak alanlarda azalır.
6. **PNG olarak indir** düğmesine basın.

Renkler model tahminidir. Bir fotoğrafın özgün renkleri gri görüntüden kesin olarak belirlenemez. **Renk hata haritası** yalnızca renkli bir kaynak yüklendiğinde kullanılabilir.

## 3. Terminalden çalıştırma

Çift tıklamaya alternatif olarak, başlatıcıların bulunduğu klasörde bir terminal açın ve sisteminize uygun komutu çalıştırın.

**Windows PowerShell**

```powershell
.\Windows_Baslat.bat
```

**macOS Terminal**

```sh
/bin/zsh ./Mac_Baslat.command
```

Projeyi ZIP yerine Git ile indirmek isterseniz aşağıdaki komutları kullanın. Satır sonlarını korumak, özellikle Windows’ta uygulamanın dosya bütünlüğü denetimi için önemlidir.

```sh
git -c core.autocrlf=false clone https://github.com/yigitataa/ChromaSense.git
cd ChromaSense
```

## 4. Sorun giderme

| Sorun | Çözüm |
| --- | --- |
| Python bulunamadı | Windows’ta `py -3.12 --version`, Mac’te `python3.12 --version` ile kurulumu kontrol edin. Python kurulumundan sonra terminali yeniden açın. |
| Mac’te başlatıcı çift tıklamayla açılmıyor | Başlatıcının bulunduğu klasörde yukarıdaki macOS Terminal komutunu çalıştırın. |
| İlk kurulum yarıda kaldı | İnternet bağlantısını ve boş disk alanını kontrol edip başlatıcıyı yeniden çalıştırın. |
| Tarayıcı açılmıyor | Terminalde hazır mesajını bekleyin. [Sunucu durumunu](http://127.0.0.1:8792/api/info) açın. Yanıtta `chromasense-v2` görünüyorsa [stüdyoya gidin](http://127.0.0.1:8792). |
| 8792 bağlantı noktası meşgul | Önceki ChromaSense penceresinde çalışan sunucuyu **Ctrl+C** ile kapatıp yeniden deneyin. |
| Dosya bütünlüğü hatası | ZIP’i yeniden indirip boş bir klasöre çıkarın. Farklı sürümlerin dosyalarını karıştırmayın. |
| Fotoğraf okunamıyor | Tek kareli JPG, PNG, WebP veya HEIC kullanın. Sınırlar 35 MiB, 50 megapiksel ve uzun kenarda 16.000 pikseldir. |

## 5. Geliştirme ve eğitim

[Frontend kaynakları](Uygulama/frontend/src) React ve TypeScript ile yazılmıştır. Node.js 22.12 veya üzeriyle `Uygulama/frontend` dizininde `npm ci` ve ardından `npm run build` çalıştırın. Bu işlem `dist` klasörünü yeniler. Canlı önizleme için uygulama açıkken `npm run dev` çalıştırın.

[Python testlerini](Uygulama/tests) ilk kurulumdan sonra `Uygulama` dizininde çalıştırın.

- macOS için `.venv/bin/python -m unittest discover -s tests`
- Windows PowerShell için `.\.venv\Scripts\python.exe -m unittest discover -s tests`

[Model eğitim notebook’unu](Uygulama/ChromaSense_V2.ipynb) Google Colab’da açıp ilk hücredeki yönergeleri izleyebilirsiniz.
