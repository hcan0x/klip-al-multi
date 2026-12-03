# -*- coding: utf-8 -*-
"""Klip olusturma: .ts parcalarini secip birlestirir ve dosya adi uretir."""
import os
import re
import subprocess
import datetime
import logging
from collections import Counter

log = logging.getLogger("klipleyici")


TR_STOP = set("""
    bir bu ve ile da de ki mi mu ve ne o su le ya ama fakat cok daha
    en gibi icin kadar sonra once her sey sey var yok oldu olan ben sen
    biz siz onlar bunu sunu bunun sunun bana sana ona boyle soyle
    hani iste yani aynen tesekkur tesekkurler sagol saol eyw ok tmm
    tamam evet hayir lan amk aq aw oha lmao kanka reis abi abla
""".split())

URL_RE = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)


def _temizle_kelimeler(mesajlar):
    sayac = Counter()
    for m in mesajlar:
        t = URL_RE.sub(" ", str(m))
        t = t.lower()
        # emoji / ozel karakterleri bosluga cevir
        t = re.sub(r"[^\w\s]", " ", t, flags=re.UNICODE)
        for kel in t.split():
            if len(kel) < 3:            # 1-2 harfli spam ele
                continue
            if kel.isdigit():
                continue
            if kel in TR_STOP:
                continue
            sayac[kel] += 1
    if not sayac:
        return None
    kel, adet = sayac.most_common(1)[0]
    if adet < 2:
        return None
    return kel


def dosya_adi_uret(yayinci, mesajlar, zaman=None):
    zaman = zaman or datetime.datetime.now()
    damga = zaman.strftime("%Y-%m-%d_%H-%M")
    kelime = _temizle_kelimeler(mesajlar) or "klip"
    kelime = re.sub(r"[^\w-]", "", kelime, flags=re.UNICODE)[:30]
    yay = re.sub(r"[^\w-]", "", (yayinci or "yayinci"), flags=re.UNICODE)[:30]
    return "%s_%s_%s.mp4" % (damga, yay, kelime)


def parcalari_birlestir(parts, hedef_mp4, ff):
    """Verilen .ts parcalarini concat demuxer ile birlestir (copy)."""
    if not parts:
        raise RuntimeError("Birlestirilecek parca yok")
    gecici = os.path.join(os.path.dirname(hedef_mp4), "_concat_list.txt")
    with open(gecici, "w", encoding="utf-8") as f:
        for p in parts:
            yol = os.path.abspath(p).replace(chr(92), "/")
            f.write("file '%s'\n" % yol)
    cmd = [
        ff, "-y", "-hide_banner", "-loglevel", "error",
        "-f", "concat", "-safe", "0", "-i", gecici,
        "-c", "copy", "-bsf:a", "aac_adtstoasc",
        hedef_mp4,
    ]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0:
            cmd2 = [
                ff, "-y", "-hide_banner", "-loglevel", "error",
                "-f", "concat", "-safe", "0", "-i", gecici,
                "-c", "copy", hedef_mp4,
            ]
            r = subprocess.run(cmd2, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0:
            raise RuntimeError("concat basarisiz: %s" % r.stderr.strip()[-400:])
    finally:
        try:
            os.remove(gecici)
        except OSError:
            pass
    return hedef_mp4


def parcalari_birlestir_dikey(parts, hedef_mp4, ff):
    """Parcalari birlestirip 9:16 dikey + bulanik arka plan olarak kaydet."""
    if not parts:
        raise RuntimeError("Birlestirilecek parca yok")
    gecici = os.path.join(os.path.dirname(hedef_mp4), "_concat_list.txt")
    with open(gecici, "w", encoding="utf-8") as f:
        for p in parts:
            yol = os.path.abspath(p).replace(chr(92), "/")
            f.write("file '%s'\n" % yol)
    vf = ("[0:v]split=2[bg][fg];"
          "[bg]scale=1080:1920:force_original_aspect_ratio=increase,"
          "crop=1080:1920,gblur=sigma=30[bgb];"
          "[fg]scale=1080:1920:force_original_aspect_ratio=decrease[fgs];"
          "[bgb][fgs]overlay=(W-w)/2:(H-h)/2[out]")
    cmd = [
        ff, "-y", "-hide_banner", "-loglevel", "error",
        "-f", "concat", "-safe", "0", "-i", gecici,
        "-filter_complex", vf, "-map", "[out]", "-map", "0:a?",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-c:a", "aac", "-b:a", "160k",
        hedef_mp4,
    ]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0:
            raise RuntimeError("dikey concat basarisiz: %s" % r.stderr.strip()[-400:])
    finally:
        try:
            os.remove(gecici)
        except OSError:
            pass
    return hedef_mp4


def parca_sec(parcalar, bas_index, son_index):
    """bas_index..son_index (dahil) araligini sinirlayarak sec."""
    if not parcalar:
        return []
    bas = max(0, bas_index)
    son = min(len(parcalar) - 1, son_index)
    if bas > son:
        return []
    return parcalar[bas:son + 1]
