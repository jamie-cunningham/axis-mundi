"""The shared social layer: who is online, where they are, and chat.

There is no world chat. Everything social is scoped to the scene (zone) a
player is standing in:

  - room chat: heard by everyone in the same zone, with a short per-zone history
  - whispers: private, player to player, wherever they are
  - presence: each player sees who else is in their zone (plus an online count)
  - ambient lines: "X arrives." / "X leaves." for the zone, not stored

Combat events for a player go only to that player's own connections.
The hub learns where players are through the `presence_of` callback, and
notices moves itself in `refresh()`, so game rules never have to call it.
"""

from __future__ import annotations

import itertools
import time
from collections import deque
from collections.abc import Callable

from fastapi import WebSocket, WebSocketDisconnect

CHAT_HISTORY = 40  # lines kept per zone
CHAT_MAX_LEN = 300

_ids = itertools.count(1)


def clean(text: str) -> str:
    return " ".join(str(text).split())[:CHAT_MAX_LEN]


class Hub:
    def __init__(self, presence_of: Callable[[str], dict | None]):
        """`presence_of(player_id)` returns a dict with at least `name` and `zone`."""
        self._conns: dict[str, set[WebSocket]] = {}
        self._presence_of = presence_of
        self._zone: dict[str, str] = {}  # last zone we told each online player about
        self.chat: dict[str, deque[dict]] = {}

    # ----- connections -----------------------------------------------------
    def online(self) -> list[str]:
        return list(self._conns)

    def is_online(self, player_id: str) -> bool:
        return player_id in self._conns

    async def connect(self, player_id: str, ws: WebSocket) -> None:
        first = player_id not in self._conns
        self._conns.setdefault(player_id, set()).add(ws)
        me = self._presence_of(player_id)
        if me:
            await ws.send_json(self._history_msg(me["zone"]))
            if first:
                self._zone[player_id] = me["zone"]
                await self._ambient(me["zone"], f"{me['name']} arrives.", skip=player_id)
        await self.broadcast_presence()

    async def disconnect(self, player_id: str, ws: WebSocket) -> None:
        conns = self._conns.get(player_id)
        if conns:
            conns.discard(ws)
            if not conns:
                del self._conns[player_id]
                zone = self._zone.pop(player_id, None)
                me = self._presence_of(player_id)
                if zone and me:
                    await self._ambient(zone, f"{me['name']} fades from view.")
        await self.broadcast_presence()

    # ----- sending ---------------------------------------------------------
    async def send_to(self, player_id: str, msg: dict) -> None:
        for ws in list(self._conns.get(player_id, ())):
            try:
                await ws.send_json(msg)
            except (WebSocketDisconnect, RuntimeError):
                # A dead socket: its own handler cleans it up on disconnect.
                continue

    def sender(self, player_id: str):
        async def send(msg: dict) -> None:
            await self.send_to(player_id, msg)

        return send

    def here(self, zone: str) -> list[str]:
        """Online player ids currently in a zone."""
        return [pid for pid in self.online() if self._zone_of(pid) == zone]

    def _zone_of(self, player_id: str) -> str | None:
        p = self._presence_of(player_id)
        return p["zone"] if p else None

    async def to_zone(self, zone: str, msg: dict, skip: str | None = None) -> None:
        for pid in self.here(zone):
            if pid != skip:
                await self.send_to(pid, msg)

    # ----- presence --------------------------------------------------------
    async def refresh(self) -> None:
        """Notice zone changes (arrivals, departures), then send presence."""
        for pid in self.online():
            me = self._presence_of(pid)
            if not me:
                continue
            old, new = self._zone.get(pid), me["zone"]
            if old == new:
                continue
            self._zone[pid] = new
            if old:
                await self._ambient(old, f"{me['name']} leaves.", skip=pid)
            await self.send_to(pid, self._history_msg(new))
            await self._ambient(new, f"{me['name']} arrives.", skip=pid)
        await self._send_presence()

    # Kept under the old name: game code calls this after every action.
    broadcast_presence = refresh

    async def _send_presence(self) -> None:
        everyone = [p | {"id": pid} for pid in self.online() if (p := self._presence_of(pid))]
        everyone.sort(key=lambda p: p["name"].lower())
        total = len(everyone)
        for pid in self.online():
            zone = self._zone_of(pid)
            players = [p for p in everyone if p["zone"] == zone]
            await self.send_to(pid, {"type": "presence", "players": players, "online": total})

    # ----- chat ------------------------------------------------------------
    def _history_msg(self, zone: str) -> dict:
        return {"type": "chat_history", "zone": zone, "messages": list(self.chat.get(zone, ()))}

    def _message(self, name: str, text: str, zone: str, kind: str) -> dict:
        return {
            "id": next(_ids),
            "kind": kind,  # chat | system | whisper | ambient
            "name": name,
            "text": text,
            "zone": zone,
            "system": kind == "system",  # kept for older clients
            "at": time.time(),
        }

    async def say(self, zone: str, name: str, text: str, *, system: bool = False) -> dict | None:
        """Room chat: everyone in the zone hears it, and it joins the zone's history."""
        text = clean(text)
        if not text:
            return None
        msg = self._message(name, text, zone, "system" if system else "chat")
        self.chat.setdefault(zone, deque(maxlen=CHAT_HISTORY)).append(msg)
        await self.to_zone(zone, {"type": "chat", "message": msg})
        return msg

    async def _ambient(self, zone: str, text: str, skip: str | None = None) -> None:
        msg = self._message("", text, zone, "ambient")
        await self.to_zone(zone, {"type": "chat", "message": msg}, skip=skip)

    async def whisper(self, from_id: str, to_id: str, text: str) -> dict | None:
        """Private message. The sender gets a copy so their feed shows it."""
        text = clean(text)
        me, them = self._presence_of(from_id), self._presence_of(to_id)
        if not text or not me or not them:
            return None
        msg = self._message(me["name"], text, "", "whisper") | {"to": them["name"]}
        await self.send_to(to_id, {"type": "chat", "message": msg})
        if to_id != from_id:
            await self.send_to(from_id, {"type": "chat", "message": msg})
        return msg

    async def notice(self, player_id: str, text: str) -> None:
        """A system line for one player only (errors from chat commands, etc.)."""
        msg = self._message("", text, "", "notice")
        await self.send_to(player_id, {"type": "chat", "message": msg})
