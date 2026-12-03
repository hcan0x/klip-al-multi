# -*- coding: utf-8 -*-
"""Klip Al - COKLU yayinci arayuzu (3 slota kadar)."""
import os
import sys
import json
import threading
import queue
import subprocess
import tkinter as tk
from tkinter import ttk, messagebox

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BOT = os.path.join(BASE_DIR, "coklu_bot.py")
CONFIG = os.path.join(BASE_DIR, "config.json")
KLIPLER = os.path.join(BASE_DIR, "klipler")
SLOT_SAYISI = 3


class Uygulama:
    def __init__(self, root):
        self.root = root
        root.title("Klip Al - Coklu")
        root.geometry("620x560")
        self.kuyruk = queue.Queue()
        self.bot_proc = None

        frm = ttk.Frame(root, padding=10)
        frm.pack(fill="both", expand=True)

        lf = ttk.LabelFrame(frm, text="Yayincilar (Kick kanal adi)", padding=6)
        lf.grid(row=0, column=0, sticky="we", pady=6)
        self.slotlar = []
        for i in range(SLOT_SAYISI):
            ttk.Label(lf, text="%d." % (i + 1)).grid(row=i, column=0, sticky="w")
            e = ttk.Entry(lf, width=40)
            e.grid(row=i, column=1, sticky="we", padx=6, pady=2)
            self.slotlar.append(e)
        lf.columnconfigure(1, weight=1)

        btns = ttk.Frame(frm)
        btns.grid(row=1, column=0, sticky="we", pady=6)
        self.btn_izle = ttk.Button(btns, text="Izlemeyi Baslat", command=self.baslat)
        self.btn_izle.pack(side="left", padx=4)
        self.btn_dur = ttk.Button(btns, text="Durdur", command=self.durdur, state="disabled")
        self.btn_dur.pack(side="left", padx=4)
        ttk.Button(btns, text="Klasoru Ac", command=self.klasor_ac).pack(side="left", padx=4)

        self.log = tk.Text(frm, height=22, width=76, state="disabled")
        self.log.grid(row=2, column=0, sticky="nsew", pady=6)
        frm.rowconfigure(2, weight=1)
        frm.columnconfigure(0, weight=1)

        self.root.after(200, self.kuyruk_isle)
        self.root.protocol("WM_DELETE_WINDOW", self._kapat)

    def yaz(self, metin):
        self.log.config(state="normal")
        self.log.insert("end", metin + "\n")
        self.log.see("end")
        self.log.config(state="disabled")

    def klasor_ac(self):
        os.makedirs(KLIPLER, exist_ok=True)
        os.startfile(KLIPLER)

    def baslat(self):
        if self.bot_proc and self.bot_proc.poll() is None:
            return
        yayincilar = []
        for e in self.slotlar:
            s = e.get().strip()
            if s:
                # URL yapistirildiysa slug'a cevir
                if "kick.com/" in s:
                    s = s.rstrip("/").split("/")[-1]
                if s not in yayincilar:
                    yayincilar.append(s)
        if not yayincilar:
            messagebox.showerror("Hata", "En az 1 yayinci adi gir")
            return
        if len(yayincilar) > SLOT_SAYISI:
            yayincilar = yayincilar[:SLOT_SAYISI]
        # config.json'a yaz
        try:
            with open(CONFIG, "r", encoding="utf-8") as f:
                cfg = json.load(f)
        except Exception:
            cfg = {}
        cfg["yayincilar"] = yayincilar
        with open(CONFIG, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=4)
        self.yaz("=== Izleme basladi: %s ===" % ", ".join(yayincilar))
        self.bot_proc = subprocess.Popen(
            [sys.executable, "-u", BOT],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace",
            cwd=BASE_DIR)
        self.btn_izle.config(state="disabled")
        self.btn_dur.config(state="normal")
        threading.Thread(target=self._oku_bot, daemon=True).start()

    def _oku_bot(self):
        proc = self.bot_proc
        for satir in proc.stdout:
            self.kuyruk.put(satir.rstrip())
        proc.wait()
        self.kuyruk.put("__BOT_BITTI__")

    def durdur(self):
        if self.bot_proc and self.bot_proc.poll() is None:
            pid = self.bot_proc.pid
            try:
                subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                               capture_output=True, timeout=15)
            except Exception as e:
                self.yaz("taskkill hatasi: %s" % e)
            try:
                self.bot_proc.terminate()
            except Exception:
                pass
            try:
                self.bot_proc.wait(timeout=10)
            except Exception:
                try:
                    self.bot_proc.kill()
                except Exception:
                    pass
            self.bot_proc = None
            self.yaz("=== Izleme durduruldu ===")
            self.btn_izle.config(state="normal")
            self.btn_dur.config(state="disabled")

    def kuyruk_isle(self):
        try:
            while True:
                m = self.kuyruk.get_nowait()
                if m == "__BOT_BITTI__":
                    self.btn_izle.config(state="normal")
                    self.btn_dur.config(state="disabled")
                else:
                    self.yaz(m)
        except queue.Empty:
            pass
        self.root.after(200, self.kuyruk_isle)

    def _kapat(self):
        self.durdur()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    Uygulama(root)
    root.mainloop()
