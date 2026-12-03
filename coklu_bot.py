# -*- coding: utf-8 -*-
"""
Coklu yayinci klip botu.
- config.json'daki 'yayincilar' listesindeki her yayincinin chat'ini dinler.
- Her yayinci icin ayri ring buffer (ffmpeg) calar.
- Yogunluk esigi asilirsa klip olusturur.
- Klip render'lari ORTAK BIR KUYRUKTA sirayla yapilir -> CPU dalgalanmasi onlenir.
"""
import os
import sys
import json
import time
import asyncio
import logging
import threading
import queue as _queue
from collections import deque

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import buffer as buffer_mod
import kick_chat as kick_mod
import klipleyici

log = logging.getLogger("ana")


def config_yukle(yol):
    with open(yol, "r", encoding="utf-8") as f:
        return json.load(f)


def log_kur(seviye):
    logging.basicConfig(
        level=getattr(logging, str(seviye).upper(), logging.INFO),
        format="%(asctime)s | %(levelname)-7s | %(name)-14s | %(message)s",
        datefmt="%H:%M:%S",
    )


class RenderKuyrugu:
    """Klip render islerini sirayla yapar. Ayni anda en fazla es_zamanli is."""
    def __init__(self, es_zamanli=1):
        self.q = _queue.Queue()
        self.es_zamanli = max(1, int(es_zamanli))
        self._threads = []
        for i in range(self.es_zamanli):
            t = threading.Thread(target=self._worker, name="render-%d" % i, daemon=True)
            t.start()
            self._threads.append(t)

    def ekle(self, is_adi, fn, *args, **kwargs):
        self.q.put((is_adi, fn, args, kwargs))
        log.info("Render kuyruguna eklendi: %s (bekleyen=%d)", is_adi, self.q.qsize())

    def _worker(self):
        while True:
            is_adi, fn, args, kwargs = self.q.get()
            try:
                log.info("Render basliyor: %s", is_adi)
                fn(*args, **kwargs)
                log.info("Render bitti: %s", is_adi)
            except Exception as e:
                log.error("Render hatasi (%s): %s", is_adi, e)
            finally:
                self.q.task_done()


class YogunlukIzleyici:
    """Tek bir yayincinin chatini izler; yogunluk patlayinca klip isini kuyruga atar."""
    def __init__(self, cfg, kanal, ring_buffer, render_kuyrugu):
        self.cfg = cfg
        self.kanal = kanal
        self.ring = ring_buffer
        self.render = render_kuyrugu
        self.referans_pencere = float(cfg.get("referans_pencere_sn", 60))
        self.kisa_pencere = float(cfg.get("kisa_pencere_sn", 5))
        self.tetik_carpani = float(cfg.get("tetik_carpani", 3.0))
        self.bitis_carpani = float(cfg.get("bitis_carpani", 1.5))
        self.min_esik = int(cfg.get("min_mesaj_esigi", 6))

        self.zaman_damgalari = deque()
        self.klip_mesajlari = []
        self.klip_aktif = False
        self.klip_baslangic = None
        self.klipler_dir = os.path.join(BASE_DIR, cfg.get("klipler_klasoru", "klipler"))
        os.makedirs(self.klipler_dir, exist_ok=True)
        self.ff = cfg.get("ffmpeg_yolu", "ffmpeg")
        self.segment_suresi = float(cfg.get("segment_suresi_sn", 2))
        self.sayi = 0
        self.baslama_zamani = time.time()
        self._son_log = 0.0

    def _oran(self, pencere_sn):
        simdi = time.time()
        esik = simdi - pencere_sn
        toplam = sum(1 for t in self.zaman_damgalari if t >= esik)
        return toplam / pencere_sn if pencere_sn > 0 else 0.0

    def _say(self, pencere_sn):
        simdi = time.time()
        esik = simdi - pencere_sn
        return sum(1 for t in self.zaman_damgalari if t >= esik)

    def mesaj_ekle(self, yazan, icerik):
        simdi = time.time()
        self.zaman_damgalari.append(simdi)
        esik = simdi - self.referans_pencere
        while self.zaman_damgalari and self.zaman_damgalari[0] < esik:
            self.zaman_damgalari.popleft()
        if self.klip_aktif:
            self.klip_mesajlari.append(icerik)
        self._degerlendir()

    def _degerlendir(self):
        kisa_say = self._say(self.kisa_pencere)
        kisa_hiz = kisa_say / self.kisa_pencere if self.kisa_pencere > 0 else 0.0
        referans_hiz = self._oran(self.referans_pencere)

        simdi_l = time.time()
        if simdi_l - self._son_log >= 15.0:
            self._son_log = simdi_l
            etkin_ref = max(referans_hiz, 0.2)
            esik = self.tetik_carpani * etkin_ref
            log.info("[%s] chat: kisa=%.2f ref=%.2f esik=%.2f msg/sn%s",
                     self.kanal, kisa_hiz, referans_hiz, esik,
                     "  [KLIP AKTIF]" if self.klip_aktif else "")

        gecen = time.time() - self.baslama_zamani
        if not self.klip_aktif:
            if gecen < self.referans_pencere:
                return
            etkin_ref = max(referans_hiz, 0.2)
            yeterli = kisa_say >= self.min_esik
            katlandi = kisa_hiz >= self.tetik_carpani * etkin_ref
            if yeterli and katlandi:
                self._klip_baslat(kisa_hiz, referans_hiz)
        else:
            bitis_esik = self.bitis_carpani * max(referans_hiz, 0.2)
            sure = time.time() - self.klip_baslangic
            max_sure = float(self.cfg.get("max_klip_suresi_sn", 90))
            min_sure = float(self.cfg.get("min_klip_suresi_sn", 8))
            if kisa_hiz <= bitis_esik and sure >= min_sure:
                self._klip_bitir("yogunluk dustu")
            elif sure >= max_sure:
                self._klip_bitir("max sure asildi")

    def _klip_baslat(self, kisa_hiz, referans_hiz):
        self.klip_aktif = True
        self.klip_baslangic = time.time()
        self.klip_mesajlari = []
        self.sayi += 1
        log.info("[%s] KLIP TETIKLENDI #%d (kisa=%.2f, ref=%.2f msg/sn)",
                 self.kanal, self.sayi, kisa_hiz, referans_hiz)

    def _klip_bitir(self, sebep):
        if not self.klip_aktif:
            return
        self.klip_aktif = False
        sure = time.time() - self.klip_baslangic
        try:
            self._kaydet(sure, sebep)
        except Exception as e:
            log.error("[%s] Klip kaydetme hatasi: %s", self.kanal, e)
        self.klip_mesajlari = []

    def _kaydet(self, sure, sebep):
        if self.ring is None:
            log.warning("[%s] Klip bitis: ring buffer yok", self.kanal)
            return
        parcalar = self.ring.ts_parcalari()
        if not parcalar:
            log.warning("[%s] Klip bitis: buffer'da parca yok", self.kanal)
            return
        geri_sarma = float(self.cfg.get("geri_sarma_sn", 20))
        toplam_sn = min(sure + geri_sarma, float(self.cfg.get("max_klip_suresi_sn", 90)))
        cevrilen = int(round(toplam_sn / self.segment_suresi))
        bas = len(parcalar) - cevrilen
        secilen = klipleyici.parca_sec(parcalar, bas, len(parcalar) - 1)
        if not secilen:
            log.warning("[%s] Klip bitis: secilecek parca yok", self.kanal)
            return
        yayinci = self.kanal
        ad = klipleyici.dosya_adi_uret(yayinci, self.klip_mesajlari)
        hedef = os.path.join(self.klipler_dir, ad)
        log.info("[%s] Klibi render kuyruguna veriyor (%d parca, ~%.0fsn, sebep=%s)",
                 self.kanal, len(secilen), toplam_sn, sebep)
        self.render.ekle(
            "%s -> %s" % (self.kanal, ad),
            klipleyici.parcalari_birlestir_dikey, secilen, hedef, self.ff)
        self.klip_mesajlari = []


async def yayinci_calistir(cfg, slug, render):
    """Tek yayinci icin: ring buffer + chat dinleme."""
    ycfg = dict(cfg)
    ycfg["kick_kanal_slug"] = slug
    ycfg["yayinci_adi"] = slug
    ycfg["buffer_klasoru"] = "temp_buffer_%s" % slug

    ring = buffer_mod.RingBuffer(ycfg)
    try:
        ring.basla()
        log.info("[%s] ring buffer basladi", slug)
    except Exception as e:
        log.error("[%s] Ring buffer baslatilamadi: %s", slug, e)
        ring = None

    izleyici = YogunlukIzleyici(ycfg, slug, ring, render)

    async def on_message(yazan, icerik):
        izleyici.mesaj_ekle(yazan, icerik)

    try:
        ch_id, cr_id = kick_mod.kanal_bilgileri(slug)
    except Exception as e:
        log.error("[%s] kanal bilgisi alinamadi: %s", slug, e)
        if ring:
            ring.durdur()
        return

    chat = kick_mod.KickChat(cr_id, on_message, channel_id=ch_id)
    log.info("[%s] dinleme basladi (channel=%s chatroom=%s)", slug, ch_id, cr_id)
    try:
        await chat.basla()
    except asyncio.CancelledError:
        pass
    finally:
        chat.durdur()
        if ring:
            ring.durdur()
        log.info("[%s] durduruldu", slug)


async def calistir(cfg):
    yayincilar = [y.strip() for y in cfg.get("yayincilar", []) if y and y.strip()]
    if not yayincilar:
        log.error("config.json 'yayincilar' listesi bos. En az 1 yayinci ekle.")
        return
    log.info("Toplam %d yayinci: %s", len(yayincilar), ", ".join(yayincilar))
    render = RenderKuyrugu(cfg.get("es_zamanli_render", 1))
    gorevler = [asyncio.create_task(yayinci_calistir(cfg, y, render)) for y in yayincilar]
    try:
        await asyncio.gather(*gorevler)
    except asyncio.CancelledError:
        for g in gorevler:
            g.cancel()


def main():
    cfg_yolu = os.path.join(BASE_DIR, "config.json")
    if len(sys.argv) > 2 and sys.argv[1] == "--config":
        cfg_yolu = sys.argv[2]
    cfg = config_yukle(cfg_yolu)
    log_kur(cfg.get("log_seviyesi", "INFO"))
    try:
        asyncio.run(calistir(cfg))
    except KeyboardInterrupt:
        log.info("Kapatiliyor (Ctrl+C)")


if __name__ == "__main__":
    main()
