# -*- coding: utf-8 -*-
"""Kick chat istemcisi - yeni Centrifugo WebSocket mimarisi."""
import asyncio
import json
import logging
import uuid

import websockets
import requests

log = logging.getLogger("kick_chat")

API_BASE = "https://web.kick.com/api/v1"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36",
    "Content-Type": "application/json",
    "Accept": "application/json",
    "Origin": "https://kick.com",
    "Referer": "https://kick.com/",
}


def kanal_bilgileri(slug):
    """slug -> (channel_id, chatroom_id)."""
    url = "https://kick.com/api/v2/channels/%s" % slug
    h = {"User-Agent": HEADERS["User-Agent"], "Accept": "application/json"}
    r = requests.get(url, headers=h, timeout=20)
    if r.status_code != 200:
        raise RuntimeError("Kanal bulunamadi (%s): HTTP %s" % (slug, r.status_code))
    d = r.json()
    channel_id = d.get("id")
    cid = (d.get("chatroom") or {}).get("id")
    if not channel_id or not cid:
        raise RuntimeError("kanal/chatroom id alinamadi: %s" % slug)
    return int(channel_id), int(cid)


def chatroom_id_bul(slug):
    """Geriye uyumluluk: sadece chatroom_id."""
    return kanal_bilgileri(slug)[1]


def _realtime_bilgi(channel_id, client_id):
    """POST ile ws url + JWT token al."""
    body1 = {"client": {"id": client_id, "type": "web"},
             "capabilities": {"accepted_providers": [{"provider": "pusher"}, {"provider": "centrifugo"}]}}
    r = requests.post("%s/realtime/channels/%d/chat/connection" % (API_BASE, channel_id),
                      headers=HEADERS, json=body1, timeout=20)
    if r.status_code != 200:
        raise RuntimeError("chat/connection HTTP %s" % r.status_code)
    ws_url = r.json()["data"]["connections"][0]["credentials"]["url"]
    r2 = requests.post("%s/realtime/auth/connection" % API_BASE,
                       headers=HEADERS, json={"client_id": client_id}, timeout=20)
    if r2.status_code != 200:
        raise RuntimeError("auth/connection HTTP %s" % r2.status_code)
    token = r2.json()["data"]["token"]
    return ws_url, token


class KickChat:
    def __init__(self, chatroom_id, on_message, channel_id=None):
        self.chatroom_id = int(chatroom_id)
        self.channel_id = int(channel_id) if channel_id else None
        self.on_message = on_message
        self._running = False

    async def _dinle(self):
        kanal = "chatrooms.%d.v2" % self.chatroom_id
        while self._running:
            try:
                client_id = str(uuid.uuid4())
                if not self.channel_id:
                    raise RuntimeError("channel_id gerekli (KickChat(channel_id=...))")
                ws_url, token = _realtime_bilgi(self.channel_id, client_id)
                async with websockets.connect(ws_url, max_size=None, ping_interval=15, ping_timeout=10) as ws:
                    await ws.send(json.dumps({"connect": {"token": token, "name": "js"}, "id": 1}))
                    await ws.send(json.dumps({"subscribe": {"channel": kanal, "flag": 1}, "id": 2}))
                    log.info("Kick chat baglandi (chatroom %s)", self.chatroom_id)
                    async for raw in ws:
                        if not self._running:
                            break
                        # Centrifugo bos ping ({}) gonderir -> {} ile yanitla
                        if raw in ("{}", b"{}"):
                            try:
                                await ws.send("{}")
                            except Exception:
                                pass
                            continue
                        try:
                            paket = json.loads(raw)
                        except Exception:
                            continue
                        push = paket.get("push")
                        if not push:
                            continue
                        data_outer = (push.get("pub") or {}).get("data") or {}
                        if "ChatMessageEvent" not in data_outer.get("event", ""):
                            continue
                        try:
                            data = json.loads(data_outer.get("data", "{}"))
                        except Exception:
                            continue
                        icerik = (data.get("content") or "").strip()
                        if not icerik:
                            continue
                        yazan = (data.get("sender") or {}).get("username", "?")
                        try:
                            await self.on_message(yazan, icerik)
                        except Exception as e:
                            log.debug("callback hata: %s", e)
            except Exception as e:
                if not self._running:
                    break
                log.warning("Kick chat koptu: %s", e)
                await asyncio.sleep(3)

    async def basla(self):
        self._running = True
        await self._dinle()

    def durdur(self):
        self._running = False
