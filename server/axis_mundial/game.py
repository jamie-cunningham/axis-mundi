"""The engine's game loop, independent of HTTP.

    travel between scenes -> explore: gather / fight -> return somewhere safe
    (the haul is banked) -> craft at a station -> use items

`Game` owns that genre-neutral loop plus the social layer (room chat,
whispers, presence). A game subclasses it and fills in the extension points:

    character_cls       its Character subclass (extra persistent fields)
    stats(p)            REQUIRED: the progression provider. Returns Stats
                        (max hp, max energy, power, title) for a character.
    new_character(name) starting inventory, journal line, etc.
    tick(p, now)        idle catch-up (pool regen, offline progress...)
    on_active(p)        active play began (e.g. end an idle activity)
    on_death(p, s)      extra death rules (e.g. an XP penalty)
    on_offline(p)       the last connection closed; return True if state changed
    extra_state(p)      game fields merged into `state()`
    extra_presence(p)   game fields merged into presence entries
    extra_content()     game fields merged into /api/content

Every public method takes a character, validates the request, mutates state,
saves, and returns something JSON-friendly. Invalid requests raise GameError
with a message meant for the player.
"""

from __future__ import annotations

import asyncio
import random
import time
from collections.abc import Callable
from dataclasses import dataclass

from . import crafting
from .character import Character
from .combat.engine import Fighter
from .combat.realtime import RtFighter
from .combat.rt_session import RtCombatSession
from .combat.session import CombatSession
from .content import MODES, Content
from .hub import Hub
from .store import Store


class GameError(Exception):
    """A refused request. The message is shown to the player; the app answers
    it with HTTP 400 `{"detail": message}`."""


@dataclass(frozen=True)
class Stats:
    """What the progression provider tells the engine about a character."""

    hp: int  # max health
    energy: int  # max combat energy
    power: float  # damage dealt and resisted scale by the power ratio
    title: str = ""  # shown next to the name (rank, class and level, realm...)


class Game:
    character_cls: type[Character] = Character

    def __init__(
        self,
        content: Content,
        store: Store,
        *,
        clock: Callable[[], float] = time.time,
        rng: random.Random | None = None,
        beat_seconds: float | None = None,  # override for tests
        tick_seconds: float | None = None,  # override for tests (gcd wall clock)
    ):
        self.content = content
        self.store = store
        self.clock = clock
        self.rng = rng or random.Random()
        self.beat_seconds = beat_seconds
        self.tick_seconds = tick_seconds
        self.hub = Hub(self.presence)
        self._players: dict[str, Character] = {}  # id -> live record (cache)
        self.combats: dict[str, CombatSession | RtCombatSession] = {}
        self.batches: dict[str, crafting.Batch] = {}
        self._tasks: set[asyncio.Task] = set()  # keep background tasks alive

    # ===== extension points =================================================
    def stats(self, p: Character) -> Stats:
        raise NotImplementedError("a game must provide stats(p): its progression")

    def new_character(self, name: str) -> Character:
        """A fresh character. Override to set starting items or a welcome line
        (call super first)."""
        p = self.character_cls.create(
            name,
            kit=list(self.content.starting_kit),
            last_tick=self.clock(),
            location=self.content.start_zone,
        )
        st = self.stats(p)
        p.hp, p.energy = st.hp, st.energy
        return p

    def tick(self, p: Character, now: float) -> None:
        """Idle catch-up for the time since `p.last_tick`. The default only fills
        an unset energy pool; games add regen and offline progress."""
        p.last_tick = now
        if p.energy < 0:
            p.energy = self.stats(p).energy

    def on_active(self, p: Character) -> None:
        """Active play (travel, explore, craft...) began. Already ticked."""

    def on_death(self, p: Character, summary: dict) -> None:
        """Game-specific death rules, after the engine's own (haul, respawn)."""

    def on_offline(self, p: Character) -> bool:
        """The character's last connection closed. True if state changed."""
        return False

    def extra_state(self, p: Character) -> dict:
        return {}

    def extra_presence(self, p: Character) -> dict:
        return {}

    def extra_content(self) -> dict:
        return {}

    def death_text(self, p: Character, summary: dict) -> str:
        where = self.content.zones[p.location].name
        return f"You fall. You wake in {where}, your pack emptied."

    # ===== accounts =========================================================
    def register(self, name: str) -> Character:
        name = " ".join(name.split())
        if not (2 <= len(name) <= 20) or not all(c.isalnum() or c in " -_'" for c in name):
            raise GameError("Names are 2-20 letters, numbers, spaces, - _ or '.")
        if self.store.by_name(name):
            raise GameError("That name is taken.")
        p = self.new_character(name)
        self._players[p.id] = p
        self.store.save(p)
        return p

    def by_token(self, token: str) -> Character | None:
        for p in self._players.values():
            if p.token == token:
                return p
        p = self.store.by_token(token)
        if p:
            self._players[p.id] = p
        return p

    def save(self, p: Character) -> None:
        self.store.save(p)

    # ===== views ============================================================
    def zone_view(self, zone_id: str) -> dict:
        z = self.content.zones[zone_id]
        return {
            "id": z.id,
            "name": z.name,
            "risk": z.risk,
            "desc": z.desc,
            "band": z.band,
            "features": z.features,
            **z.extra,
            "exits": [{"id": e, "name": self.content.zones[e].name} for e in z.exits],
        }

    def state(self, p: Character) -> dict:
        self._tick(p)
        st = self.stats(p)
        combat = self.combats.get(p.id)
        batch = self.batches.get(p.id)
        return {
            "id": p.id,
            "name": p.name,
            "title": st.title,
            "hp": round(p.hp),
            "max_hp": st.hp,
            "energy": round(p.energy),
            "max_energy": st.energy,
            "power": st.power,
            "location": self.zone_view(p.location),
            "inventory": p.inventory,
            "haul": p.haul,
            "kit": p.kit,
            "mastery": p.mastery,
            "auto_fill": p.auto_fill,
            "combat_mode": self.combat_mode(p),
            "log": p.log[-12:],
            "log_end": p.log_count,
            "combat": combat.view() if combat and not combat.outcome else None,
            "crafting": batch.public() if batch else None,
        } | self.extra_state(p)

    def presence(self, player_id: str) -> dict | None:
        p = self._players.get(player_id)
        if not p:
            return None
        return {
            "name": p.name,
            "zone": p.location,
            "where": self.content.zones[p.location].name,
            "title": self.stats(p).title,
            "fighting": player_id in self.combats,
        } | self.extra_presence(p)

    def content_view(self) -> dict:
        """Static game data the client needs for labels and hints."""
        c = self.content
        return {
            "energy_name": c.combat.energy_name,
            "actions": {a.id: dict(a.__dict__) for a in c.actions.values()},
            "statuses": {s.id: {"name": s.name, "desc": s.desc} for s in c.statuses.values()},
            "items": {
                i.id: {"name": i.name, "desc": i.desc, "usable": bool(i.use)}
                for i in c.items.values()
            },
            "recipes": {
                r.id: {
                    "ingredients": r.ingredients,
                    "output": r.output,
                    "steps": r.steps,
                    "band": list(r.band),
                }
                for r in c.recipes.values()
            },
            "crafting": {
                "station": c.crafting.station,
                "raise": c.crafting.raise_,
                "lower": c.crafting.lower,
                "drift": list(c.crafting.drift),
                "start_heat": c.crafting.start_heat,
            },
        } | self.extra_content()

    async def push_state(self, p: Character) -> None:
        await self.hub.send_to(p.id, {"type": "state", "state": self.state(p)})
        await self.hub.broadcast_presence()

    # ===== guards ===========================================================
    def _not_fighting(self, p: Character) -> None:
        if p.id in self.combats:
            raise GameError("You are in the middle of a fight!")

    def _in_safe_zone(self, p: Character, doing: str) -> None:
        if not self.content.zones[p.location].safe:
            raise GameError(f"You can only {doing} somewhere safe.")

    def _tick(self, p: Character) -> None:
        if p.location not in self.content.zones:  # a zone removed since this save
            p.location = self.content.death.respawn
        self.tick(p, self.clock())

    # ===== travel ===========================================================
    def travel(self, p: Character, dest: str) -> dict:
        self._not_fighting(p)
        here = self.content.zones[p.location]
        if dest not in here.exits:
            raise GameError("You can't get there from here.")
        self._tick(p)
        self.on_active(p)
        p.location = dest
        zone = self.content.zones[dest]
        # No journal line for plain travel: the scene itself changes.
        if zone.safe and p.haul:
            banked = p.bank_haul()
            p.note("You stow your haul: " + self.fmt(banked) + ".")
        self.save(p)
        return self.state(p)

    # ===== exploring and combat ============================================
    async def explore(self, p: Character) -> dict:
        self._not_fighting(p)
        zone = self.content.zones[p.location]
        if not zone.explore:
            raise GameError("There is nothing to explore here.")
        self._tick(p)
        if p.hp < 1:
            raise GameError("You are too injured. Rest or heal first.")
        self.on_active(p)
        ev = self.rng.choices(zone.explore, weights=[e["weight"] for e in zone.explore])[0]
        event: dict = {"kind": ev["kind"]}
        if ev["kind"] == "gather":
            qty = self.rng.randint(*ev["qty"])
            p.add(p.haul, ev["item"], qty)
            name = self.content.items[ev["item"]].name
            event["text"] = f"You find {qty} {name} and tuck it into your pack."
        elif ev["kind"] == "encounter":
            enemy = self.content.enemies[ev["enemy"]]
            event["text"] = f"A {enemy.name} blocks your path!"
            event["enemy"] = enemy.id
            self.start_combat(p, enemy.id)
        else:
            event["text"] = ev.get("text", "Nothing happens.")
        p.note(event["text"])
        self.save(p)
        return {"event": event, "state": self.state(p)}

    def combat_mode(self, p: Character) -> str:
        return p.combat_mode if p.combat_mode in MODES else self.content.combat.mode

    def set_combat_mode(self, p: Character, mode: str) -> dict:
        if mode not in MODES:
            raise GameError(f"Combat mode is one of: {', '.join(MODES)}.")
        p.combat_mode = mode
        self.save(p)
        return self.state(p)

    def kit(self, p: Character) -> list[str]:
        """The character's kit, dropping actions that no longer exist and adding
        new starting ones (saves from older builds)."""
        kit = [a for a in p.kit if a in self.content.actions]
        kit += [a for a in self.content.starting_kit if a not in kit]
        p.kit = kit
        return kit

    def start_combat(self, p: Character, enemy_id: str) -> CombatSession | RtCombatSession:
        st = self.stats(p)
        stats = {
            "name": p.name,
            "hp": max(1, round(p.hp)),
            "max_hp": st.hp,
            "energy": round(p.energy),  # the persistent pool, not a fresh one per fight
            "max_energy": st.energy,
            "power": st.power,
            "kit": list(self.kit(p)),
            "mastery": p.mastery,  # shared dict: technique use counts persist
            "can_flee": True,
        }
        enemy = self.content.enemies[enemy_id]
        session: CombatSession | RtCombatSession
        if self.combat_mode(p) == "gcd":
            session = RtCombatSession(
                self.content,
                RtFighter(**stats),
                enemy,
                self.hub.sender(p.id),
                auto_fill=p.auto_fill,
                rng=self.rng,
                tick_seconds=self.tick_seconds,
            )
        else:
            session = CombatSession(
                self.content,
                Fighter(**stats),
                enemy,
                self.hub.sender(p.id),
                auto_fill=p.auto_fill,
                rng=self.rng,
                beat_seconds=self.beat_seconds,
                **({"result_pause": 0.0} if self.beat_seconds else {}),
            )
        self.combats[p.id] = session
        session.start()
        task = asyncio.create_task(self._after_combat(p, session))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return session

    async def _after_combat(self, p: Character, session: CombatSession | RtCombatSession) -> None:
        try:
            outcome = await session.wait()
        finally:
            self.combats.pop(p.id, None)
        enemy = session.enemy
        me = session.sides[0].fighter
        p.hp = me.hp
        p.energy = me.energy
        summary: dict = {"outcome": outcome, "enemy": enemy.name, "loot": {}}
        if outcome == "victory":
            for drop in enemy.loot:
                if self.rng.random() < drop["chance"]:
                    qty = self.rng.randint(*drop["qty"])
                    p.add(p.haul, drop["item"], qty)
                    summary["loot"][drop["item"]] = qty
            loot = self.fmt(summary["loot"]) if summary["loot"] else "nothing"
            p.note(f"You defeat the {enemy.name}. Loot: {loot}.")
        elif outcome == "defeat":
            self._die(p, summary)
        else:
            p.note(f"You escape from the {enemy.name}.")
        self.save(p)
        await self.hub.send_to(p.id, {"type": "combat_end", "summary": summary})
        await self.push_state(p)

    def _die(self, p: Character, summary: dict) -> None:
        rules = self.content.death
        lost = dict(p.haul) if rules.lose_haul else {}
        if rules.lose_haul:
            p.haul.clear()
        p.location = rules.respawn
        self.on_active(p)
        p.hp = max(1, round(self.stats(p).hp * rules.respawn_hp_fraction))
        summary["lost"] = lost
        self.on_death(p, summary)
        p.note(self.death_text(p, summary))

    async def combat_input(self, p: Character, msg: dict) -> None:
        session = self.combats.get(p.id)
        if not session:
            return
        if msg["type"] == "use" and isinstance(msg.get("action"), str):
            await session.use(msg["action"])
        elif msg["type"] == "select":
            await session.select(msg.get("action"), commit=bool(msg.get("commit")))
        elif msg["type"] == "commit":
            await session.select(msg.get("action", session.sides[0].selection), commit=True)

    def set_auto_fill(self, p: Character, on: bool) -> dict:
        p.auto_fill = on
        if p.id in self.combats:
            self.combats[p.id].set_auto_fill(on)
        self.save(p)
        return self.state(p)

    # ===== items ============================================================
    def use_item(self, p: Character, item_id: str) -> dict:
        """Consume an item. Engine effects: `heal` (hp) and `energy`. A game adds
        more by overriding `apply_item` (call super)."""
        self._not_fighting(p)
        item = self.content.items.get(item_id)
        if not item or not item.use:
            raise GameError("You can't use that.")
        if not p.take(item_id, 1):
            raise GameError("You don't have one.")
        self._tick(p)
        self.apply_item(p, item.use)
        p.note(f"You use a {item.name}.")
        self.save(p)
        return self.state(p)

    def apply_item(self, p: Character, use: dict) -> None:
        st = self.stats(p)
        if heal := use.get("heal", 0):
            p.hp = min(st.hp, p.hp + heal)
        if energy := use.get("energy", 0):
            p.energy = min(st.energy, p.energy + energy)

    # ===== crafting =========================================================
    def craft_start(self, p: Character, ingredients: dict[str, int]) -> dict:
        self._not_fighting(p)
        rules = self.content.crafting
        if rules.station not in self.content.zones[p.location].features:
            raise GameError(f"You need {rules.station_name} to craft.")
        if p.id in self.batches:
            raise GameError("You are already crafting.")
        ingredients = {k: int(v) for k, v in ingredients.items() if int(v) > 0}
        if not ingredients:
            raise GameError("Add some ingredients first.")
        for item, qty in ingredients.items():
            if item not in self.content.items or p.count(item) < qty:
                raise GameError("You don't have those ingredients.")
        self._tick(p)
        self.on_active(p)
        for item, qty in ingredients.items():
            p.take(item, qty)
        self.batches[p.id] = crafting.start(self.content, ingredients, self.rng)
        p.note("You begin a batch with " + self.fmt(ingredients) + ".")
        self.save(p)
        return self.state(p)

    def craft_tend(self, p: Character, move: str) -> dict:
        batch = self.batches.get(p.id)
        if not batch:
            raise GameError("You have nothing in progress.")
        try:
            crafting.tend(self.content, batch, move, self.rng)
        except ValueError as e:
            raise GameError(str(e)) from e
        result = None
        if batch.done:
            made = crafting.result(self.content, batch)
            del self.batches[p.id]
            result = {"item": None, "name": "", "qty": 0, "good": batch.good, "steps": batch.steps}
            if made:
                item, qty = made
                p.add(p.inventory, item, qty)
                name = self.content.items[item].name
                result |= {"item": item, "name": name, "qty": qty}
                p.note(f"The batch yields {qty} {name}.")
            else:
                p.note("The batch is ruined.")
            self.save(p)
        return {"batch": batch.public(), "result": result, "state": self.state(p)}

    # ===== social ===========================================================
    async def chat(self, p: Character, text: str) -> None:
        """Room chat: only people in the same scene hear it."""
        await self.hub.say(p.location, p.name, text)

    async def whisper(self, p: Character, to_name: str, text: str) -> None:
        """Whispers are room-scale: the listener must be in the same scene."""
        want = " ".join(str(to_name).split()).lower()
        target = next(
            (
                o
                for pid in self.hub.here(p.location)
                if (o := self._players.get(pid)) and o.name.lower() == want
            ),
            None,
        )
        if not target:
            await self.hub.notice(p.id, f"No one called {to_name} is here to hear you.")
            return
        await self.hub.whisper(p.id, target.id, text)

    # ===== helpers ==========================================================
    def fmt(self, bag: dict[str, int]) -> str:
        return ", ".join(f"{q} {self.content.items[i].name}" for i, q in bag.items())
