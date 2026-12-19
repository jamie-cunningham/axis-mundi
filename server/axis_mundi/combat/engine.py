"""Pure beat-combat rules: no clocks, no networking, no randomness of its own.

The engine knows nothing about who controls a fighter (player, NPC AI, auto
mode). Each beat, both sides hand in an action id (or None for "pass") and
`resolve_beat` returns what happened. Timing (the beat window, early resolve)
lives in `session.py`; decision making for NPCs lives in `ai.py`.

Resolution order for one beat
  0. Range: the fight has a shared range band ("near" / "far") held in an
     `Arena`. Movement actions resolve first, so stepping back makes a strike
     whiff and closing in lets it land.
  1. Work out each side's effective action: staggered fighters pass, fighters
     channeling a technique keep channeling (or release when it completes),
     and an action they can't afford in energy becomes a pass.
  2. Pay energy costs (techniques pay when they start channeling).
  3. Hits: strikes and released techniques deal damage, scaled by the
     defender's action (`defense`), statuses (`Exposed`) and the power ratio.
  4. Reactions: `on_defend` (Guard staggers a blocked striker), `baits` (a
     Feint into a Guard leaves the guard Exposed), interrupts (a landed
     strike cancels a channeling technique).
  5. Energy recovery, status ticking, flee checks, and death checks.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from ..content import Action, Content

PASS = "pass"
CHANNEL = "channel"


@dataclass
class Arena:
    """Shared spatial state of a fight. Only a range band for now; elevation,
    terrain and more bands can be added here later."""

    range: str = "near"


@dataclass
class Fighter:
    """One side of a fight. Players and NPCs use the exact same structure."""

    name: str
    hp: int
    max_hp: int
    energy: int
    max_energy: int
    power: float
    kit: list[str]
    mastery: dict[str, int] = field(default_factory=dict)  # action id -> uses
    statuses: dict[str, int] = field(default_factory=dict)  # status id -> beats left
    channeling: str | None = None  # technique id being wound up
    channel_left: int = 0  # channel beats remaining before release
    can_flee: bool = False

    @property
    def alive(self) -> bool:
        return self.hp > 0

    def public(self, content: Content) -> dict:
        """What anyone watching the fight may see about this fighter."""
        tell = None
        if self.channeling:
            act = content.actions[self.channeling]
            tell = {
                "action": act.id,
                "name": act.name,
                "text": act.tell,
                "releases_in": self.channel_left,
            }
        return {
            "name": self.name,
            "hp": self.hp,
            "max_hp": self.max_hp,
            "energy": self.energy,
            "max_energy": self.max_energy,
            "statuses": dict(self.statuses),
            "tell": tell,
        }


@dataclass
class Outcome:
    """Per-side result of one beat."""

    action: str  # what actually happened: an action id, "pass", or "channel"
    category: str = ""  # offense / defense / movement / utility, for presentation
    airborne: bool = False
    whiffed: bool = False  # attacked but the target was out of reach
    damage_dealt: int = 0
    damage_taken: int = 0
    interrupted: bool = False
    fled: bool = False
    notes: list[str] = field(default_factory=list)


def mastery_mult(uses: int) -> float:
    """Skills grow by use: +1% damage per 5 uses, capped at +25%."""
    return 1.0 + min(uses // 5, 25) / 100


def is_locked(f: Fighter, content: Content) -> bool:
    """True if this fighter has no choice this beat (channeling or staggered)."""
    if f.channeling:
        return True
    return any(content.statuses[s].forced_pass for s in f.statuses)


def available_actions(f: Fighter, content: Content) -> list[str]:
    """Actions this fighter could pick right now (energy permitting)."""
    if is_locked(f, content):
        return []
    out = []
    for aid in f.kit:
        a = content.actions[aid]
        if a.flee_chance and not f.can_flee:
            continue
        if f.energy >= a.cost:
            out.append(aid)
    return out


def _effective(f: Fighter, choice: str | None, content: Content) -> tuple[str, Action | None]:
    """Turn a raw choice into what the fighter actually does this beat."""
    if any(content.statuses[s].forced_pass for s in f.statuses):
        return PASS, None
    if f.channeling:
        act = content.actions[f.channeling]
        if f.channel_left <= 0:
            return act.id, act  # release
        return CHANNEL, act
    if choice is None or choice not in f.kit:
        return PASS, None
    act = content.actions[choice]
    if f.energy < act.cost or (act.flee_chance and not f.can_flee):
        return PASS, None
    return act.id, act


def resolve_beat(
    a: Fighter,
    b: Fighter,
    choice_a: str | None,
    choice_b: str | None,
    content: Content,
    rng: random.Random,
    arena: Arena | None = None,
) -> tuple[Outcome, Outcome]:
    """Resolve one beat between fighters `a` and `b`, mutating both (and arena)."""
    arena = arena if arena is not None else Arena()
    fighters = (a, b)
    eff = [_effective(a, choice_a, content), _effective(b, choice_b, content)]
    out = [Outcome(action=eff[0][0]), Outcome(action=eff[1][0])]
    # Statuses applied this beat only take effect from the next beat.
    new_status: list[dict[str, int]] = [{}, {}]
    started_channel = [False, False]

    # 1-2. Pay costs; begin channeling new techniques.
    for i, f in enumerate(fighters):
        tag, act = eff[i]
        if act is None or tag == CHANNEL:
            continue
        if act.is_technique and f.channeling is None:
            # Committed a technique this beat: pay now, channel from this beat.
            f.energy -= act.cost
            f.channeling = act.id
            f.channel_left = act.windup - 1
            started_channel[i] = True
            eff[i] = (CHANNEL, act)
            out[i].action = CHANNEL
            out[i].notes.append(f"begins channeling {act.name}")
        elif not act.is_technique:
            f.energy -= act.cost

    # 2b. Movement. Opposite moves cancel out.
    moves = set()
    for i in (0, 1):
        tag, act = eff[i]
        if act is not None and act.move and tag != CHANNEL:
            moves.add(act.move)
    if len(moves) == 1:
        arena.range = moves.pop()

    # 3. Hits.
    def attack_of(i: int) -> tuple[str, int, Action] | None:
        tag, act = eff[i]
        if act is None or tag == CHANNEL:
            return None
        if act.kind == "strike" or (act.is_technique and act.damage):
            return act.kind, act.damage, act
        return None

    attacks = [attack_of(0), attack_of(1)]
    for i, atk in enumerate(attacks):
        if atk is None:
            continue
        kind, base, act = atk
        j = 1 - i
        attacker, defender = fighters[i], fighters[j]
        def_tag, def_act = eff[j]
        if arena.range not in act.reach:
            out[i].whiffed = True
            out[i].notes.append(f"{act.name} falls short")
            continue
        mult = 1.0
        if def_act is not None and def_tag != CHANNEL:
            mult *= def_act.defense.get(kind, 1.0)
        for s in defender.statuses:
            mult *= content.statuses[s].damage_taken_mult
        dmg = base * mult * attacker.power / defender.power
        dmg *= mastery_mult(attacker.mastery.get(act.id, 0))
        dmg = max(0, round(dmg))
        defender.hp -= dmg
        out[i].damage_dealt += dmg
        out[j].damage_taken += dmg

        # 4a. Defender reacts (e.g. Guard staggers a blocked striker).
        if def_act is not None and def_tag != CHANNEL and kind in def_act.on_defend:
            status = def_act.on_defend[kind]
            new_status[i][status] = content.statuses[status].duration
            out[j].notes.append(f"{def_act.name} leaves them {content.statuses[status].name}")
        # 4b. Interrupts cancel a channeling technique that hasn't released.
        if act.interrupts and dmg > 0 and defender.channeling and def_tag == CHANNEL:
            out[j].interrupted = True
            out[j].notes.append(f"{content.actions[defender.channeling].name} is interrupted")
            defender.channeling = None
            defender.channel_left = 0

    # 4c. Baits (Feint into Guard).
    for i in (0, 1):
        tag, act = eff[i]
        their_tag, their_act = eff[1 - i]
        if act is None or tag == CHANNEL or their_act is None or their_tag == CHANNEL:
            continue
        status = act.baits.get(their_act.kind)
        if status:
            new_status[1 - i][status] = content.statuses[status].duration
            out[i].notes.append(f"{act.name} draws out their {their_act.name}")

    # 5. Recovery, technique release bookkeeping, flee.
    for i, f in enumerate(fighters):
        tag, act = eff[i]
        if act is not None:
            out[i].category = act.category
            out[i].airborne = act.airborne and tag != CHANNEL
        if tag == PASS:
            f.energy += content.beat.pass_gain
        elif act is not None and tag != CHANNEL:
            f.energy += act.gain
            f.mastery[act.id] = f.mastery.get(act.id, 0) + 1
            if act.is_technique:
                f.channeling = None  # released
            if act.flee_chance and rng.random() < act.flee_chance:
                out[i].fled = True
        elif tag == CHANNEL and f.channeling and not started_channel[i]:
            f.channel_left -= 1
        f.energy = max(0, min(f.energy, f.max_energy))
        f.hp = max(0, f.hp)
        # Tick existing statuses, then add the new ones.
        f.statuses = {s: n - 1 for s, n in f.statuses.items() if n - 1 > 0}
        f.statuses.update(new_status[i])

    return out[0], out[1]
