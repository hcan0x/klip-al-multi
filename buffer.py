# -*- coding: utf-8 -*-
"""Dairesel tampon (ring buffer).
yt-dlp -g ile canli akis linkini alir, ffmpeg -c copy ile 2snlik .ts parcalari uretir.
"""
import os
import time
import subprocess
import logging

log = logging.getLogger("buffer")


def akis_linki_al(cfg):
    slug = cfg.get("kick_kanal_slug") or cfg.get("yayinci_adi")
    url = "https://kick.com/%s" % slug
    cmd = [cfg.get("yt_dlp_bin", "yt-dlp"), "-g", "--no-warnings"]
    if cfg.get("cookies_dosyasi"):
        cmd += ["--cookies", cfg["cookies_dosyasi"]]
    cmd.append(url)
    log.info("Akis linki aliniyor: %s", url)
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError("yt-dlp -g basarisiz: %s" % r.stderr.strip()[-500:])
    satirlar = [s.strip() for s in r.stdout.splitlines() if s.strip()]
    return satirlar[-1] if satirlar else None


class RingBuffer:
    def __init__(self, cfg):
        self.cfg = cfg
        self.buffer_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                       cfg.get("buffer_klasoru", "temp_buffer"))
        os.makedirs(self.buffer_dir, exist_ok=True)
        self.ff = cfg.get("ffmpeg_yolu", "ffmpeg")
        self.proc = None
        self._basla_zamani = None

    def _hayaletleri_temizle(self):
        """SADECE bu buffer klasorune yazan takili ffmpeg'i oldur.
        Coklu modda baska yayincinin ffmpeg'ini oldurmemek icin
        desen olarak tam klasor adini kullaniyoruz."""
        try:
            desen = "*%s*" % os.path.basename(os.path.abspath(self.buffer_dir))
            ps = (
                "(Get-CimInstance Win32_Process -Filter \"Name='ffmpeg.exe'\" | "
                "Where-Object { $_.CommandLine -like '%s' }).ProcessId" % desen
            )
            out = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps],
                capture_output=True, text=True, timeout=20).stdout
            pids = [x.strip() for x in out.split() if x.strip().isdigit()]
            for pid in pids:
                log.warning("Takili ffmpeg bulundu (pid=%s, desen=%s), olduruluyor", pid, desen)
                subprocess.run(["taskkill", "/PID", pid, "/T", "/F"],
                               capture_output=True, timeout=15)
        except Exception as e:
            log.debug("hayalet temizligi atlandi: %s", e)

    def basla(self):
        self._hayaletleri_temizle()
        link = akis_linki_al(self.cfg)
        if not link:
            raise RuntimeError("Akis linki bulunamadi")
        seg = int(self.cfg.get("segment_suresi_sn", 2))
        wrap = int(self.cfg.get("segment_wrap", 30))
        out = os.path.join(self.buffer_dir, "live_%06d.ts")
        cmd = [
            self.ff, "-y", "-hide_banner", "-loglevel", "error",
            "-i", link,
            "-c", "copy",
            "-f", "segment",
            "-segment_time", str(seg),
            "-segment_wrap", str(wrap),
            "-reset_timestamps", "0",
            out,
        ]
        log.info("Ring buffer baslatiliyor (segment=%ss, wrap=%s)", seg, wrap)
        self._basla_zamani = time.time()
        self.proc = subprocess.Popen(cmd)

    def ts_parcalari(self):
        if not os.path.isdir(self.buffer_dir):
            return []
        dosyalar = []
        for ad in os.listdir(self.buffer_dir):
            if ad.endswith(".ts"):
                p = os.path.join(self.buffer_dir, ad)
                try:
                    dosyalar.append((os.path.getmtime(p), p))
                except OSError:
                    pass
        dosyalar.sort()
        return [p for _, p in dosyalar]

    def saglikli(self):
        return self.proc is not None and self.proc.poll() is None

    def durdur(self):
        # ffmpeg'i (ve varsa cocuklarini) zorla oldur, yoksa arkada kalip
        # buffer klasorunu kilitler ve sonraki klipler alinamaz.
        if self.proc and self.proc.poll() is None:
            pid = self.proc.pid
            try:
                # Windows: tum process agacini oldur
                subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                               capture_output=True, timeout=15)
            except Exception as e:
                log.warning("taskkill basarisiz (%s): %s", pid, e)
            try:
                self.proc.terminate()
            except Exception:
                pass
            try:
                self.proc.wait(timeout=10)
            except Exception:
                try:
                    self.proc.kill()
                except Exception:
                    pass
        self.proc = None
        log.info("Ring buffer durduruldu (ffmpeg olduruldu)")
