# 🎬 Klip Al — Çoklu Yayıncı Otomatik Klip Botu

Kick yayıncılarının canlı sohbetini (chat) gerçek zamanlı izleyip, **sohbet yoğunluğu patladığında** (bir olay, komik an, reaksiyon patlaması) o anı otomatik olarak kliplere ayıran bir bot.

Tek bir yayıncı için değil, **aynı anda birden fazla yayıncı** için çalışacak şekilde tasarlandı. Basit bir masaüstü arayüzü (Tkinter) ile kontrol edilir; senin bir şey yapmana gerek kalmadan klipler arka planda otomatik olarak kesilip kaydedilir.

---

## ✨ Ne İşe Yarar / Neden Kullanılır?

Canlı yayınlarda en değerli anlar, **chat'in aniden patladığı** anlardır. Chat normal akışında sakin giderken; ilginç bir olay, komik bir hata, bir tepki anında dakikalar içinde yüzlerce mesaj ardı ardına düşer.

Bu bot tam olarak bunu yakalar:

- 🔴 Yayını **sürekli** arka planda kaydeder (ring buffer).
- 💬 Chat mesaj hızını saniye saniye ölçer.
- 📈 Mesaj yoğunluğu, son 60 saniyelik ortalamanın **belirli bir katını** (varsayılan **3x**) aştığında "burası klip" der.
- ✂️ O anı, geriye doğru birkaç saniyeyi de katarak otomatik keser.
- 📱 Klibi **dikey (vertical) formata** çevirir (TikTok / Reels / Shorts için hazır).
- 📝 Dosya adını chat'te en çok geçen anlamlı kelimeden üretir (ör. `2026-01-01_20-30_maj3r_komik.mp4`).

Böylece yayıncı ya da editör, saatlerce VOD izleyip klip aramak zorunda kalmadan **"en iyi anlar"ın hazır klip klasörüne düşmesini** sağlar. Klip kanalları, editörler ve yayıncıların kendi arşivleri için idealdir.

---

## 🏗️ Nasıl Çalışır? (Mimari)

Proje 5 bağımsız modülden oluşur. Beyin `coklu_bot.py` içinde, diğerleri ona yardım eder:

```
                    ┌──────────────────────────────┐
                    │         arayuz.py            │
                    │   (Tkinter masaüstü arayüz)   │
                    └───────────────┬──────────────┘
                                    │  başlat / durdur
                                    ▼
        ┌───────────────────────────────────────────────┐
        │               coklu_bot.py (beyin)             │
        │   YogunlukIzleyici + RenderKuyrugu            │
        │   her yayıncı için ayrı asyncio task           │
        └───────┬───────────────────┬─────────────┬─────┘
                │                   │             │
                ▼                   ▼             ▼
        ┌──────────────┐   ┌──────────────┐   ┌──────────────┐
        │  buffer.py   │   │kick_chat.py  │   │klipleyici.py │
        │ RingBuffer   │   │ WebSocket    │   │ kes + birleştir│
        │ yt-dlp+ffmpeg│   │ chat dinle   │   │ + dikey format│
        └──────────────┘   └──────────────┘   └──────────────┘
```

### 1. `buffer.py` — Ring Buffer (yayın kaydı)
Yayının canlı akışını `yt-dlp` ile alır, `ffmpeg` ile **2 saniyelik `.ts` parçalara** böler. Bu parçaları döngüsel (ring) bir tamponda tutar. Böylece "geri sarma" her zaman hazırdır — klip anı geldiğinde son N saniye zaten diskte vardır.

### 2. `kick_chat.py` — Chat dinleyicisi
Kick'in **Centrifugo WebSocket** mimarisi üzerinden chat odasına bağlanır ve tüm mesajları canlı olarak alır. (REST ile oda bilgisi, WebSocket ile mesaj akışı.)

### 3. `coklu_bot.py` — Beyin
- **`YogunlukIzleyici`**: Her yayıncı için chat mesajlarını zaman damgasıyla toplar. Kısa pencere (varsayılan 5sn) mesaj sayısını, referans pencere (varsayılan 60sn) ortalamasıyla karşılaştırır. Oran `tetik_carpani`'nı aşarsa **klip başlatır**; düşünce (bitiş çarpanı) **klibi sonlandırır**.
- **`RenderKuyrugu`**: Kliplerin kesim/birleştirme işini eş zamanlı bir iş kuyruğunda yapar. Birden fazla yayıncı aynı anda klip tetiklerse render sırayla ama kesintisiz sürer.

### 4. `klipleyici.py` — Klip üretici
Teklif edilen `.ts` parçalarını `ffmpeg concat` ile birleştirir, **dikey formata** (9:16) getirir ve dosya adını chat mesajlarındaki en anlamlı kelimeden üretir (Türkçe stop-word temizliği ile).

### 5. `arayuz.py` — Masaüstü arayüz
Tkinter tabanlı, **3 slota kadar** yayıncı ekleyebileceğin bir pencere. Başlat/durdur butonları, klipler klasörünü açma ve canlı bot çıktısı log penceresi.

---

## 🚀 Kurulum

### Gereksinimler
- **Python 3.9+**
- **[yt-dlp](https://github.com/yt-dlp/yt-dlp)** — yayın akış linkini almak için
- **[ffmpeg](https://ffmpeg.org/)** — parçalama & kliplere dönüştürme için

> ⚠️ Bu bot **canlı yayın kaydı** yapar. Kullanacağın yayıncının ve platformun şartlarını, telif/kullanım haklarını gözetmek senin sorumluluğundadır. Yalnızca izinli/kendi kanallarında veya kişisel arşiv amaçlı kullan.

### 1) Depoyu indir
```bash
git clone https://github.com/hcan0x/klip-al-multi.git
cd klip-al-multi
```

### 2) Python paketleri
```bash
pip install -r requirements.txt
```

### 3) yt-dlp ve ffmpeg
```bash
# Windows (winget)
winget install yt-dlp.yt-dlp
winget install Gyan.FFmpeg

# macOS (brew)
brew install yt-dlp ffmpeg

# Linux (apt)
sudo apt install ffmpeg
pip install yt-dlp
```

> ffmpeg'i farklı bir yere kurduysan, `config.json` içindeki `ffmpeg_yolu` alanını güncelle.

---

## ▶️ Kullanım

### Arayüz ile (önerilen)
```bash
python arayuz.py
```
1. Açılan pencerede bir slot seç, **Kick kullanıcı adını** yaz (ör. `maj3r`).
2. **Başlat** butonuna bas.
3. Chat patladıkça klipler `klipler/` klasörüne otomatik düşer.
4. **Klipler Klasörü** butonu ile sonuçları aç.

### Komut satırı ile
```bash
python coklu_bot.py
# veya özel bir config ile:
python coklu_bot.py --config benim_config.json
```

Yayıncı listesi `config.json` içindeki `yayincilar` dizisinden okunur:
```json
{
    "yayincilar": ["maj3r", "jahrein", "wtcn"]
}
```

---

## ⚙️ Ayarlar (`config.json`)

| Anahtar | Açıklama | Varsayılan |
|---|---|---|
| `yayincilar` | İzlenecek Kick kullanıcı adları listesi | `["maj3r"]` |
| `yt_dlp_bin` | yt-dlp komutu/yolu | `"yt-dlp"` |
| `ffmpeg_yolu` | ffmpeg çalıştırılabilir yolu | sistem PATH |
| `segment_suresi_sn` | Kayıt parçası süresi (sn) | `2` |
| `segment_wrap` | Ring tamponda tutulan parça sayısı | `30` |
| `klipler_klasoru` | Kliplerin kaydedileceği klasör | `"klipler"` |
| `referans_pencere_sn` | Yoğunluk ortalaması için pencere (sn) | `60` |
| `kisa_pencere_sn` | Anlık mesaj sayım penceresi (sn) | `5` |
| `tetik_carpani` | Klibe başlamak için ortalamanın kaç katı | `3.0` |
| `bitis_carpani` | Klibi bitirmek için eşik katı | `1.5` |
| `geri_sarma_sn` | Klibe anın kaç sn gerisinden başlansın | `20` |
| `min_klip_suresi_sn` | En kısa klip süresi (sn) | `8` |
| `max_klip_suresi_sn` | En uzun klip süresi (sn) | `90` |
| `min_mesaj_esigi` | Klip için minimum chat mesajı sayısı | `6` |
| `log_seviyesi` | Log detayı (`INFO`, `DEBUG`, ...) | `"INFO"` |
| `es_zamanli_render` | Aynı anda kaç klip render edilsin | `1` |
| `cookies_dosyasi` | (Opsiyonel) yt-dlp çerez dosyası | — |

**İpuçları:**
- Çok fazla yanlış klip çıkıyorsa `tetik_carpani`'nı yükselt (ör. 4.0) ve `min_mesaj_esigi`'ni artır.
- Az klip çıkıyorsa `tetik_carpani`'nı düşür (ör. 2.5).
- Daha uzun/geri sarmalı klipler için `geri_sarma_sn` ve `max_klip_suresi_sn` ile oyna.

---

## 📁 Proje Yapısı
```
klip-al-multi/
├── arayuz.py          # Tkinter masaüstü arayüz
├── arayuz.bat         # Windows için tek tıkla başlatıcı
├── coklu_bot.py       # Ana bot (beyin)
├── buffer.py          # Ring buffer / yayın kaydı
├── kick_chat.py       # Kick chat WebSocket istemcisi
├── klipleyici.py      # Klip kesme + birleştirme + dikey format
├── config.json        # Ayarlar
├── requirements.txt   # Python bağımlılıkları
├── klipler/           # Üretilen klipler (git'e girmez)
└── temp_buffer_*/     # Geçici kayıt parçaları (git'e girmez)
```

---

## ❓ Sık Sorulanlar

**Bot açılıyor ama klip çıkmıyor?**
Chat sakinse ya da `tetik_carpani` çok yüksekse olur. `min_mesaj_esigi` ve `tetik_carpani` değerlerini biraz düşürmeyi dene.

**`yt-dlp` bulunamadı hatası alıyorum?**
yt-dlp'nin PATH'te olduğundan emin ol veya `config.json` içindeki `yt_dlp_bin` alanına tam yolunu ver.

**Klipler silinmiyor / disk doluyor?**
`temp_buffer_*` klasörlerini ara sıra temizle. Geçici parçalar otomatik döngüyle kırpılsa da elle temizlik faydalı olur.

**Kick dışında platform destekliyor mu?**
Şu an yalnızca **Kick** için chat dinleyicisi var. Twitch/YouTube desteği katkıya açıktır — `kick_chat.py`'ye paralel bir istemci yazıp `coklu_bot.py`'ye bağlayabilirsin.

---

## 🤝 Katkı

Issue açabilir, fork'layıp PR gönderebilirsin. Yeni platform desteği, farklı dikey formatlar veya gelişmiş yoğunluk algoritması güzel katkılar olur.

## 📜 Lisans

MIT Lisansı — bkz. [LICENSE](LICENSE). Özgürce kullan, değiştir, paylaş.
