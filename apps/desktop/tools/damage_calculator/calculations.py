"""Core damage calculation for the Cordy's Lab desktop Damage Calculator."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

LEVEL = 50
RANDOM_ROLLS = tuple(range(85, 101))
SPREAD_DAMAGE_MULTIPLIER = 0.75
CRITICAL_DAMAGE_MULTIPLIER = 1.5


@dataclass(frozen=True)
class DamageResult:
    """All per-attack damage values that can be shared by the UI."""

    outcomes: tuple[tuple[int, float], ...] | None
    damage_range: tuple[int, int] | None
    percent_range: tuple[float, float] | None
    self_damage: dict[str, Any] | None = None
    multipliers: tuple[tuple[str, float], ...] = ()
    recovery: tuple[tuple[str, tuple[int, int]], ...] = ()
    dynamic_power_range: tuple[int, int] | None = None

TERRAIN_MOVE_TYPES = {
    "electric": "electric",
    "grassy": "grass",
    "misty": "fairy",
    "psychic": "psychic",
}
TERRAIN_PULSE_TYPES = {
    "electric": "electric",
    "grassy": "grass",
    "misty": "fairy",
    "psychic": "psychic",
}
WEATHER_BALL_TYPES = {
    "sun": "fire",
    "rain": "water",
    "sand": "rock",
    "snow": "ice",
}
NATURE_POWER_MOVES = {
    None: ("normal", 80),
    "electric": ("electric", 90),
    "grassy": ("grass", 90),
    "misty": ("fairy", 95),
    "psychic": ("psychic", 90),
}
GRASSY_TERRAIN_WEAKENED_MOVES = {"bulldoze", "earthquake", "magnitude"}
UTILITY_UMBRELLA_ITEMS = {"utility-umbrella", "utilityumbrella"}
AIR_BALLOON_ITEMS = {"air-balloon", "airballoon"}
IRON_BALL_ITEMS = {"iron-ball", "ironball"}
HEAVY_DUTY_BOOTS_ITEMS = {"heavy-duty-boots", "heavydutyboots"}

# Field protection and the documented exceptions supported by the local
# Champions move/ability data. The UI exposes the active side conditions;
# these sets describe how a selected attack interacts with them.
SCREEN_BREAKING_MOVES = {"brickbreak", "psychicfangs", "ragingbull"}
PROTECTION_BYPASS_MOVES = {"mightycleave"}
SCREEN_BYPASS_ABILITIES = {"infiltrator"}
# Champions applies the same reduced-protection rule to both abilities. This
# is intentionally separate from moves that bypass Protect completely.
PROTECTION_QUARTER_DAMAGE_ABILITIES = {"unseen-fist", "piercing-drill"}
SWITCH_OUT_POWER_MOVES = {"pursuit"}
MOLD_BREAKER_ABILITIES = {"mold-breaker", "teravolt", "turboblaze"}
TARGET_STAT_STAGE_IGNORING_MOVES = {"darkestlariat", "sacredsword"}
ABSORBING_ABILITIES = {
    "earth-eater": "ground",
    "volt-absorb": "electric",
    "lightning-rod": "electric",
    "motor-drive": "electric",
    "water-absorb": "water",
    "storm-drain": "water",
    "sap-sipper": "grass",
}

# These are the HP-dependent callbacks that can be evaluated from the two
# current-HP values exposed by the calculator.  The remaining callbacks in
# the imported data (for example Counter and Mirror Coat) need damage from a
# previous attack and therefore stay unsupported until that battle state is
# available.
HP_DEPENDENT_POWER_MOVES = {
    "waterspout",
    "eruption",
    "dragonenergy",
    "flail",
    "reversal",
    "crushgrip",
    "hardpress",
    "brine",
}
HP_DEPENDENT_DAMAGE_MOVES = {
    "superfang",
    "naturesmadness",
    "ruination",
    "endeavor",
    "finalgambit",
}

# Standard type chart: only non-neutral matchups are listed.
TYPE_EFFECTIVENESS: dict[str, dict[str, float]] = {
    "normal": {"rock": 0.5, "steel": 0.5, "ghost": 0.0},
    "fire": {"fire": 0.5, "water": 0.5, "grass": 2, "ice": 2, "bug": 2, "rock": 0.5, "dragon": 0.5, "steel": 2},
    "water": {"fire": 2, "water": 0.5, "grass": 0.5, "ground": 2, "rock": 2, "dragon": 0.5},
    "electric": {"water": 2, "electric": 0.5, "grass": 0.5, "ground": 0, "flying": 2, "dragon": 0.5},
    "grass": {"fire": 0.5, "water": 2, "grass": 0.5, "poison": 0.5, "ground": 2, "flying": 0.5, "bug": 0.5, "rock": 2, "dragon": 0.5, "steel": 0.5},
    "ice": {"fire": 0.5, "water": 0.5, "grass": 2, "ice": 0.5, "ground": 2, "flying": 2, "dragon": 2, "steel": 0.5},
    "fighting": {"normal": 2, "ice": 2, "poison": 0.5, "flying": 0.5, "psychic": 0.5, "bug": 0.5, "rock": 2, "ghost": 0, "dark": 2, "steel": 2, "fairy": 0.5},
    "poison": {"grass": 2, "poison": 0.5, "ground": 0.5, "rock": 0.5, "ghost": 0.5, "steel": 0, "fairy": 2},
    "ground": {"fire": 2, "electric": 2, "grass": 0.5, "poison": 2, "flying": 0, "bug": 0.5, "rock": 2, "steel": 2},
    "flying": {"electric": 0.5, "grass": 2, "fighting": 2, "bug": 2, "rock": 0.5, "steel": 0.5},
    "psychic": {"fighting": 2, "poison": 2, "psychic": 0.5, "dark": 0, "steel": 0.5},
    "bug": {"fire": 0.5, "grass": 2, "fighting": 0.5, "poison": 0.5, "flying": 0.5, "psychic": 2, "ghost": 0.5, "dark": 2, "steel": 0.5, "fairy": 0.5},
    "rock": {"fire": 2, "ice": 2, "fighting": 0.5, "ground": 0.5, "flying": 2, "bug": 2, "steel": 0.5},
    "ghost": {"normal": 0, "psychic": 2, "ghost": 2, "dark": 0.5},
    "dragon": {"dragon": 2, "steel": 0.5, "fairy": 0},
    "dark": {"fighting": 0.5, "psychic": 2, "ghost": 2, "dark": 0.5, "fairy": 0.5},
    "steel": {"fire": 0.5, "water": 0.5, "electric": 0.5, "ice": 2, "rock": 2, "steel": 0.5, "fairy": 2},
    "fairy": {"fire": 0.5, "fighting": 2, "poison": 0.5, "dragon": 2, "dark": 2, "steel": 0.5},
}

TYPE_ITEMS: dict[str, set[str]] = {
    "adamant-orb": {"steel", "dragon"}, "lustrous-orb": {"water", "dragon"},
    "griseous-orb": {"ghost", "dragon"}, "legend-plate": set(),
    "silk-scarf": {"normal"}, "silver-powder": {"bug"}, "metal-coat": {"steel"},
    "soft-sand": {"ground"}, "hard-stone": {"rock"}, "miracle-seed": {"grass"},
    "black-glasses": {"dark"}, "black-belt": {"fighting"}, "magnet": {"electric"},
    "mystic-water": {"water"}, "sharp-beak": {"flying"}, "poison-barb": {"poison"},
    "never-melt-ice": {"ice"}, "spell-tag": {"ghost"}, "twisted-spoon": {"psychic"},
    "charcoal": {"fire"}, "dragon-fang": {"dragon"}, "pixie-plate": {"fairy"},
    "rose-incense": {"grass"}, "sea-incense": {"water"},
}

RESIST_BERRIES = {
    "occa-berry": "fire", "passho-berry": "water", "wacan-berry": "electric",
    "rindo-berry": "grass", "yache-berry": "ice", "chople-berry": "fighting",
    "kebia-berry": "poison", "shuca-berry": "ground", "coba-berry": "flying",
    "payapa-berry": "psychic", "tanga-berry": "bug", "charti-berry": "rock",
    "kasib-berry": "ghost", "haban-berry": "dragon", "colbur-berry": "dark",
    "babiri-berry": "steel", "roseli-berry": "fairy", "chilan-berry": "normal",
}

# Held items that can change the target's HP between two consecutive hits.
# The triggers and healing amounts mirror the item data used by the rest of
# Cordy's Lab.  They are kept explicit here because the KO simulation needs
# the effect timing, not just the item description.
RECOVERY_BERRIES = {
    "berry-juice": ("half", 20),
    "oran-berry": ("half", 10),
    "sitrus-berry": ("half", "quarter"),
    "figy-berry": ("half", "eighth"),
    "wiki-berry": ("half", "eighth"),
    "mago-berry": ("half", "eighth"),
    "aguav-berry": ("half", "eighth"),
    "iapapa-berry": ("half", "eighth"),
}
END_TURN_RECOVERY_ITEMS = {"leftovers", "black-sludge"}
CONTACT_DAMAGE_ABILITIES = {"rough-skin", "iron-barbs"}
CONTACT_DAMAGE_ITEMS = {"rocky-helmet"}
CONTACT_SUPPRESSING_ABILITIES = {"long-reach"}
CONTACT_SUPPRESSING_ITEMS = {"protective-pads"}
RECOIL_BLOCKING_ABILITIES = {"rock-head"}
LIFE_ORB_ITEM = "life-orb"
FOCUS_SASH_ITEM = "focus-sash"

# These moves either carry regular recoil metadata or inflict crash damage
# when they miss.  Champions uses the same Reckless/Achtlos power boost for
# all of them, even though the imported move records only expose recoil for
# Risikotackle.
RECKLESS_RECOIL_MOVES = {"doubleedge", "highjumpkick", "axekick"}

# Knock Off's 1.5x power clause applies only when the held item can actually
# be removed.  The item data intentionally keeps the general item catalogue
# separate from move callbacks, so the species-specific exceptions are kept
# here as a small, explicit rules table.
KNOCK_OFF_PLATE_ITEMS = {
    "flame-plate", "splash-plate", "zap-plate", "meadow-plate",
    "icicle-plate", "fist-plate", "toxic-plate", "earth-plate",
    "sky-plate", "mind-plate", "insect-plate", "stone-plate",
    "spooky-plate", "draco-plate", "dread-plate", "iron-plate",
    "pixie-plate",
}
KNOCK_OFF_DRIVE_ITEMS = {
    "douse-drive", "shock-drive", "burn-drive", "chill-drive",
}
KNOCK_OFF_MEMORY_ITEMS = {
    "fighting-memory", "flying-memory", "poison-memory", "ground-memory",
    "rock-memory", "bug-memory", "ghost-memory", "steel-memory",
    "fire-memory", "water-memory", "grass-memory", "electric-memory",
    "psychic-memory", "ice-memory", "dragon-memory", "dark-memory",
    "fairy-memory",
}
KNOCK_OFF_OGERPON_MASKS = {
    "wellspring-mask", "hearthflame-mask", "cornerstone-mask", "teal-mask",
}
KNOCK_OFF_ALWAYS_PROTECTED_ITEMS = {
    "blue-orb", "red-orb", "adamant-orb", "lustrous-orb", "griseous-orb",
    "griseous-core", "rusted-sword", "rusted-shield",
}

# Self-HP loss that is encoded in the move description rather than in the
# regular ``recoil`` field.  These moves are successful attacks, but consume
# a fixed fraction of the user's maximum HP after use.
SELF_MAX_HP_LOSS_MOVES = {
    "struggle": (1, 4),
    "mindblown": (1, 2),
    "steelbeam": (1, 2),
    "chloroblast": (1, 2),
}

TYPE_CHANGING_ABILITIES = {
    "aerilate": ("flying", 1.3),
    "pixilate": ("fairy", 1.3),
    "refrigerate": ("ice", 1.3),
    "galvanize": ("electric", 1.2),
    "dragonize": ("dragon", 1.2),
}

# These effects need state that is not part of the current UI. The abilities
# remain selectable, but their conditional mechanics are deliberately neutral
# in this calculation version.
CONDITIONAL_ABILITIES = {
    "chlorophyll", "swift-swim", "sand-rush", "slush-rush", "unburden",
    "quick-feet", "toxic-boost", "flare-boost",
    "moxie", "beast-boost", "soul-heart", "defiant", "competitive", "weak-armor",
    "steam-engine", "anger-shell", "berserk", "defeatist", "slow-start",
}

# Moves whose damage formula uses a non-standard offensive or defensive stat.
# The move data is sourced from the Champions/Showdown move descriptions, but
# these two overrides are kept explicit here so the damage formula does not
# depend on parsing human-readable descriptions at runtime.
USER_DEFENSE_AS_ATTACK_MOVES = {"bodypress"}
TARGET_DEFENSE_AS_SPECIAL_DEFENSE_MOVES = {
    "psyshock",
    "psystrike",
    "secretsword",
}


def _effective_defender_ability(
    attacker_ability: str | None,
    defender_ability: str | None,
) -> str | None:
    """Return the target ability that remains active for this attack.

    Champions follows the normal Mold Breaker family rule: the attacker's
    ability suppresses a defensive ability for the duration of this move.
    The UI still keeps the selected ability, but the calculation must not let
    it block or modify the current attack.
    """
    if attacker_ability in MOLD_BREAKER_ABILITIES:
        return None
    return defender_ability


def _move_is_contact(
    move: Mapping[str, Any],
    category: str | None = None,
) -> bool:
    """Return whether the selected move makes physical contact."""
    if "contact" in _move_properties(move):
        return True
    return (
        str(move.get("api_name") or "").casefold() == "shellsidearm"
        and str(category or "").casefold() == "physical"
    )


def _parental_bond_applies(
    move: Mapping[str, Any],
    attacker_ability: str | None,
) -> bool:
    """Return whether Family Bond creates its additional hit for a move."""
    if attacker_ability != "parental-bond":
        return False
    category = str(move.get("category") or "status").casefold()
    if category not in {"physical", "special"}:
        return False
    effects = _move_effects(move)
    properties = _move_properties(move)
    return not bool(
        move.get("is_spread_move")
        or effects.get("multi_hit")
        or effects.get("one_hit_ko")
        or effects.get("self_destruct")
        or "noparentalbond" in properties
    )


def _weather_is_suppressed(
    attacker_ability: str | None,
    defender_ability: str | None,
) -> bool:
    return attacker_ability == "cloud-nine" or defender_ability == "cloud-nine"


def _calculation_ability(ability_id: str | None) -> str | None:
    """Return only ability mechanics supported without field modifiers."""
    return None if ability_id in CONDITIONAL_ABILITIES else ability_id


def _field_id(value: Any) -> str | None:
    """Normalize a field selector from the UI to its calculation id."""
    if value is None:
        return None
    normalized = str(value).casefold().strip().replace("_", "-")
    if normalized in {"", "none", "keiner", "keine", "clear"}:
        return None
    aliases = {
        "sunnyday": "sun",
        "raindance": "rain",
        "sandstorm": "sand",
        "hail": "snow",
        "snowscape": "snow",
        "electricterrain": "electric",
        "grassyterrain": "grassy",
        "mistyterrain": "misty",
        "psychicterrain": "psychic",
        "magicroom": "magic-room",
        "wonderroom": "wonder-room",
    }
    return aliases.get(normalized, normalized)


def _field_side(field_modifiers: Mapping[str, Any] | None, key: str) -> Mapping[str, Any]:
    if not isinstance(field_modifiers, Mapping):
        return {}
    value = field_modifiers.get(key)
    return value if isinstance(value, Mapping) else {}


def _side_item_record(
    side: Mapping[str, Any] | None,
    item_id: str | None,
) -> Mapping[str, Any] | None:
    """Return the selected item's shared data record for side-specific rules."""
    if not isinstance(side, Mapping) or not item_id:
        return None
    record = side.get("item_data")
    if not isinstance(record, Mapping):
        return None
    record_id = str(record.get("api_name") or "").casefold()
    selected_id = str(item_id).casefold()
    return record if not record_id or record_id == selected_id else None


def _fling_power(
    item_id: str | None,
    attacker_side: Mapping[str, Any] | None,
) -> int | None:
    """Resolve Schleuder's power from the imported item data.

    The calculator deliberately does not contain a second item-power table.
    The UI passes the selected record from ``data/items.json`` in the attacker
    side state.  A scalar ``fling_power`` fallback is kept for pure callers
    and tests that provide the same imported value without the full record.
    """
    if not item_id or str(item_id).casefold() in {"none", "null"}:
        return None
    record = _side_item_record(attacker_side, item_id)
    raw_power = record.get("fling_power") if record is not None else None
    if raw_power is None and isinstance(attacker_side, Mapping):
        raw_power = attacker_side.get("fling_power")
    try:
        power = int(raw_power)
    except (TypeError, ValueError):
        return None
    return power if power > 0 else None


def _fling_is_available(
    item_id: str | None,
    attacker_side: Mapping[str, Any] | None,
    attacker_ability: str | None = None,
) -> bool:
    """Return whether Schleuder can use the currently held item."""
    side = attacker_side if isinstance(attacker_side, Mapping) else {}
    ability = str(attacker_ability or side.get("ability") or "").casefold()
    if ability == "klutz" or side.get("embargo"):
        return False
    return _fling_power(item_id, side) is not None


def _is_grounded(
    form: Mapping[str, Any],
    ability_id: str | None,
    item_id: str | None,
    gravity: bool,
) -> bool:
    """Return whether a Pokémon is grounded for terrain and Ground effects."""
    if gravity:
        return True
    if item_id in IRON_BALL_ITEMS:
        return True
    if "flying" in {str(value).casefold() for value in form.get("types", [])}:
        return False
    if ability_id in {"levitate", "eelevate"}:
        return False
    if item_id in AIR_BALLOON_ITEMS:
        return False
    return True


def _utility_umbrella_active(item_id: str | None, magic_room: bool) -> bool:
    return not magic_room and item_id in UTILITY_UMBRELLA_ITEMS


def _effective_priority(
    move: Mapping[str, Any],
    terrain: str | None,
    attacker_grounded: bool,
) -> int:
    try:
        priority = int(move.get("priority") or 0)
    except (TypeError, ValueError):
        priority = 0
    if (
        str(move.get("api_name") or "").casefold() == "grassyglide"
        and terrain == "grassy"
        and attacker_grounded
    ):
        priority += 1
    return priority


def _move_type_and_ability_boost(
    move: Mapping[str, Any],
    ability_id: str | None,
) -> tuple[str, float]:
    """Resolve type-changing abilities and their built-in power boosts."""
    move_type = str(move.get("type") or "normal")
    properties = {str(value) for value in move.get("properties", [])}
    if ability_id == "normalize":
        return "normal", 1.0
    if ability_id == "liquid-voice" and "sound" in properties:
        return "water", 1.0
    if ability_id in TYPE_CHANGING_ABILITIES and move_type == "normal":
        return TYPE_CHANGING_ABILITIES[ability_id]
    return move_type, 1.0


def _resolve_move_type(
    move: Mapping[str, Any],
    ability_id: str | None,
    terrain: str | None,
    weather_for_attacker: str | None,
    attacker_grounded: bool,
    attacker_form: Mapping[str, Any] | None = None,
    attacker_side: Mapping[str, Any] | None = None,
) -> tuple[str, float]:
    """Resolve a move's effective type and type-changing ability boost."""
    move_name = str(move.get("api_name") or "").casefold()
    base_move_type, type_ability_boost = _move_type_and_ability_boost(
        move,
        ability_id,
    )
    form_name = str((attacker_form or {}).get("api_name") or "").casefold()
    side = attacker_side if isinstance(attacker_side, Mapping) else {}
    if move_name == "ragingbull":
        raging_bull_types = {
            "tauros-paldea-combat-breed": "fighting",
            "tauros-paldea-blaze-breed": "fire",
            "tauros-paldea-aqua-breed": "water",
        }
        move_type = raging_bull_types.get(form_name, "normal")
    elif move_name == "aurawheel":
        selected_type = str(side.get("aura_wheel_type") or "electric").casefold()
        move_type = selected_type if selected_type in {"electric", "dark"} else "electric"
    elif move_name == "naturepower":
        move_type = NATURE_POWER_MOVES.get(
            terrain,
            NATURE_POWER_MOVES[None],
        )[0]
    elif move_name == "weatherball" and weather_for_attacker in WEATHER_BALL_TYPES:
        move_type = WEATHER_BALL_TYPES[weather_for_attacker]
    elif move_name == "terrainpulse" and terrain in TERRAIN_PULSE_TYPES and attacker_grounded:
        move_type = TERRAIN_PULSE_TYPES[terrain]
    else:
        move_type = base_move_type
    return move_type, type_ability_boost


def _move_effects(move: Mapping[str, Any]) -> Mapping[str, Any]:
    effects = move.get("effects") or {}
    return effects if isinstance(effects, Mapping) else {}


def _fraction_value(value: Any) -> tuple[int, int] | None:
    """Read a positive ``[numerator, denominator]`` fraction from move data."""
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        return None
    try:
        numerator, denominator = int(value[0]), int(value[1])
    except (TypeError, ValueError):
        return None
    if numerator <= 0 or denominator <= 0:
        return None
    return numerator, denominator


def _round_half_up_fraction(value: int, numerator: int, denominator: int) -> int:
    """Round a positive fraction the way the imported move data specifies."""
    return max(1, math.floor((value * numerator) / denominator + 0.5))


def _move_recoil_fraction(move: Mapping[str, Any]) -> tuple[int, int] | None:
    return _fraction_value(_move_effects(move).get("recoil"))


def _life_orb_recoil_applies(
    move: Mapping[str, Any],
    attacker_ability: str | None,
    attacker_item: str | None,
) -> bool:
    """Return whether this damaging move causes Life Orb's HP loss."""
    if attacker_item != LIFE_ORB_ITEM:
        return False
    if attacker_ability == "magic-guard":
        return False
    # Sheer Force removes Life Orb's recoil when it suppresses a move's
    # secondary effect, while a move without a secondary effect still costs
    # the normal Life Orb HP.
    if attacker_ability == "sheer-force" and _move_effects(move).get("secondary_effects"):
        return False
    return True


def _self_max_hp_loss(
    move: Mapping[str, Any],
    attacker_ability: str | None,
    attacker_max_hp: int,
) -> int:
    """Return fixed user HP loss for supported self-damaging moves."""
    move_name = str(move.get("api_name") or "").casefold()
    fraction = SELF_MAX_HP_LOSS_MOVES.get(move_name)
    if fraction is None:
        return 0
    if move_name == "chloroblast" and attacker_ability in {"magic-guard", "rock-head"}:
        return 0
    if move_name in {"mindblown", "steelbeam"} and attacker_ability == "magic-guard":
        return 0
    # Struggle explicitly ignores Rock Head in the source move description.
    numerator, denominator = fraction
    return max(1, math.ceil(attacker_max_hp * numerator / denominator))


def _critical_hit_is_active(
    move: Mapping[str, Any],
    requested: bool,
    defender_ability: str | None,
) -> bool:
    """Resolve a requested/guaranteed Crit once for the whole calculator.

    Keeping this in one place is important for multi-hit moves: the UI can
    select a number of critical hits, while moves such as Surging Strikes
    make every hit critical. Battle Armor and Shell Armor still prevent the
    critical-hit effect.
    """
    return bool(requested or _move_effects(move).get("always_critical")) and defender_ability not in {
        "battle-armor",
        "shell-armor",
    }


def _side_bool(side: Mapping[str, Any], *keys: str) -> bool:
    """Return the first explicitly supplied boolean side-state value."""
    for key in keys:
        value = side.get(key)
        if isinstance(value, bool):
            return value
    return False


def _side_int(side: Mapping[str, Any], *keys: str, default: int = 0) -> int:
    """Read a bounded integer-like move-state value from a side mapping."""
    for key in keys:
        value = side.get(key)
        if isinstance(value, bool):
            continue
        try:
            return int(value)
        except (TypeError, ValueError):
            continue
    return int(default)


def _rivalry_multiplier(side: Mapping[str, Any]) -> float:
    """Resolve the explicit Rivalry state from the modifier panel."""
    value = side.get("rivalry")
    try:
        value = int(value)
    except (TypeError, ValueError):
        return 1.0
    if value > 0:
        return 1.25
    if value < 0:
        return 0.75
    return 1.0


def _status_is_active(status: Any) -> bool:
    if status is None or status is False:
        return False
    normalized = str(status).casefold().strip().replace("_", "-")
    return normalized not in {"", "none", "clear", "healthy", "healthy-status"}


def _status_is_poisoned(status: Any) -> bool:
    if not _status_is_active(status):
        return False
    normalized = str(status).casefold().strip().replace("_", "-")
    return normalized in {"psn", "poison", "tox", "toxic", "badly-poisoned"}


def _status_is_burned(status: Any) -> bool:
    if not _status_is_active(status):
        return False
    return str(status).casefold().strip().replace("_", "-") in {"brn", "burn"}


def _status_is_nonvolatile(status: Any) -> bool:
    return _status_is_active(status)


def _compact_identifier(value: Any) -> str:
    """Return an item/form identifier in the spelling used by callbacks."""
    return "".join(character for character in str(value or "").casefold() if character.isalnum())


def _is_mega_stone_identifier(item_id: str) -> bool:
    """Recognise the local mega-stone ids without importing the UI data layer."""
    normalized = str(item_id or "").casefold()
    # Every mega stone in the shared catalogue contains ``ite``. Evolite is
    # the only regular item with the same substring and is explicitly
    # excluded.
    return normalized != "eviolite" and "ite" in normalized


def _item_can_be_removed(
    item_id: str | None,
    defender_form: Mapping[str, Any] | None = None,
) -> bool:
    """Return whether Knock Off can remove the selected item.

    The normal case is removable.  The exceptions mirror the Champions
    callback data: Mega Stones, species-locked form items, Plates/Drives/
    Memories, Ogerpon's masks and active Booster Energy are protected only
    when held by the corresponding species.
    """
    normalized_item = str(item_id or "").casefold().strip()
    if normalized_item in {"", "none", "null"}:
        return False

    form = defender_form if isinstance(defender_form, Mapping) else {}
    form_id = _compact_identifier(form.get("api_name"))

    if _is_mega_stone_identifier(normalized_item):
        if "mega" in form_id:
            return False
        # Base forms can also hold their compatible stone before Mega
        # Evolution.  All catalogue ids start with the base species id.
        return normalized_item.replace("-", "").startswith(form_id) if form_id else True

    if normalized_item in KNOCK_OFF_PLATE_ITEMS and form_id.startswith("arceus"):
        return False
    if normalized_item in KNOCK_OFF_DRIVE_ITEMS and form_id.startswith("genesect"):
        return False
    if normalized_item in KNOCK_OFF_MEMORY_ITEMS and form_id.startswith("silvally"):
        return False
    if normalized_item in KNOCK_OFF_OGERPON_MASKS and form_id.startswith("ogerpon"):
        return False

    protected_species = {
        "blue-orb": "kyogre",
        "red-orb": "groudon",
        "adamant-orb": "dialga",
        "lustrous-orb": "palkia",
        "griseous-orb": "giratina",
        "griseous-core": "giratina",
        "rusted-sword": "zacian",
        "rusted-shield": "zamazenta",
    }
    required_species = protected_species.get(normalized_item)
    if required_species and form_id.startswith(required_species):
        return False

    if normalized_item == "booster-energy":
        ability_ids = {
            str(ability.get("api_name") or "").casefold()
            for ability in (form.get("abilities") or [])
            if isinstance(ability, Mapping)
        }
        paradox_exceptions = {"gougingfire", "ragingbolt", "ironboulder", "ironcrown"}
        if (
            form_id not in paradox_exceptions
            and {"protosynthesis", "quark-drive"} & ability_ids
        ):
            return False

    return True


def _knock_off_power_multiplier(
    defender_item: str | None,
    defender_form: Mapping[str, Any] | None,
) -> float:
    """Return Knock Off's power multiplier for the current target state."""
    return 1.5 if _item_can_be_removed(defender_item, defender_form) else 1.0


def _switch_out_power_multiplier(
    move: Mapping[str, Any],
    defender_side: Mapping[str, Any],
) -> float:
    """Return the power multiplier for attacks against a switching target."""
    if not defender_side.get("switch_out"):
        return 1.0
    move_name = str(move.get("api_name") or "").casefold()
    if move_name in SWITCH_OUT_POWER_MOVES:
        return 2.0
    effects = _move_effects(move)
    multiplier = effects.get("switch_out_power_multiplier")
    if isinstance(multiplier, (int, float)) and not isinstance(multiplier, bool):
        return max(1.0, float(multiplier))
    if effects.get("switch_out_power"):
        return 2.0
    return 1.0


def _move_properties(move: Mapping[str, Any]) -> set[str]:
    return {str(value).casefold() for value in move.get("properties", [])}


def _defender_ability_blocks_move(
    ability_id: str | None,
    move: Mapping[str, Any],
    move_type: str,
) -> bool:
    """Return whether a defensive ability makes this move deal no damage."""
    properties = _move_properties(move)
    if ability_id in {"flash-fire", "well-baked-body"} and move_type == "fire":
        return True
    if ability_id == "dry-skin" and move_type == "water":
        return True
    if ABSORBING_ABILITIES.get(ability_id) == move_type:
        return True
    if ability_id == "soundproof" and "sound" in properties:
        return True
    if ability_id == "bulletproof" and properties & {"bullet", "ball", "bomb"}:
        return True
    return False


def _move_bypasses_protection(move: Mapping[str, Any]) -> bool:
    move_name = str(move.get("api_name") or "").casefold()
    effects = _move_effects(move)
    return bool(effects.get("breaks_protect")) or move_name in PROTECTION_BYPASS_MOVES


def _protection_damage_multiplier(
    move: Mapping[str, Any],
    attacker_ability: str | None,
    defender_side: Mapping[str, Any],
    category: str | None = None,
) -> float:
    """Return damage through the selected Protect effect.

    Normal damaging moves are blocked.  Moves with the imported
    ``breaks_protect`` metadata and Mighty Cleave bypass it completely.
    Unseen Fist and the Champions-only Piercing Drill deal one quarter of the
    normal damage through protection when the move makes contact.
    """
    if not defender_side.get("protect"):
        return 1.0
    if _move_bypasses_protection(move):
        return 1.0
    properties = _move_properties(move)
    if (
        _move_is_contact(move, category)
        and attacker_ability in PROTECTION_QUARTER_DAMAGE_ABILITIES
    ):
        return 0.25
    return 0.0


def _screen_damage_multiplier(
    move: Mapping[str, Any],
    category: str,
    attacker_ability: str | None,
    defender_side: Mapping[str, Any],
    critical_hit: bool,
    battle_mode: str,
) -> float:
    """Return the active Reflect/Light Screen/Aurora Veil multiplier."""
    if critical_hit:
        return 1.0
    move_name = str(move.get("api_name") or "").casefold()
    if attacker_ability in SCREEN_BYPASS_ABILITIES or move_name in SCREEN_BREAKING_MOVES:
        return 1.0

    reduction = 2 / 3 if _is_doubles(battle_mode) else 0.5
    # Aurora Veil already covers both categories and does not stack with a
    # matching Reflect or Light Screen.
    if defender_side.get("aurora_veil"):
        return reduction
    if category == "physical" and defender_side.get("reflect"):
        return reduction
    if category == "special" and defender_side.get("light_screen"):
        return reduction
    return 1.0


def stat_stage_multiplier(stage: int) -> float:
    """Return the battle multiplier for a Pokémon stat stage (-6…+6)."""
    stage = max(-6, min(6, int(stage)))
    return (2 + stage) / 2 if stage >= 0 else 2 / (2 - stage)


def _battle_stat(
    stats: Mapping[str, int],
    stat_key: str,
    stat_stages: Mapping[str, int] | None,
    *,
    stage_key: str | None = None,
    minimum: int = 1,
    ignore_negative_stage: bool = False,
    ignore_positive_stage: bool = False,
) -> int:
    """Return a battle stat after stat stages and critical-hit exceptions."""
    try:
        value = int(stats.get(stat_key, minimum))
    except (TypeError, ValueError):
        value = minimum
    value = max(minimum, value)

    stage = 0
    if stat_stages:
        try:
            stage = int(stat_stages.get(stage_key or stat_key, 0))
        except (TypeError, ValueError):
            stage = 0
    if ignore_negative_stage and stage < 0:
        stage = 0
    if ignore_positive_stage and stage > 0:
        stage = 0
    return max(minimum, math.floor(value * stat_stage_multiplier(stage)))


def _stage_bonus(
    stat_stages: Mapping[str, int] | None,
    stat_key: str,
    bonus: int,
) -> Mapping[str, int]:
    """Return stat stages with one temporary modifier applied."""
    updated = dict(stat_stages or {})
    try:
        current = int(updated.get(stat_key, 0))
    except (TypeError, ValueError):
        current = 0
    updated[stat_key] = max(-6, min(6, current + int(bonus)))
    return updated


def _is_doubles(battle_mode: str) -> bool:
    """Return whether the selected battle mode uses spread-move reduction."""
    return str(battle_mode).casefold() in {
        "doubles",
        "double",
        "doppelkampf",
        "vgc",
    }


def _form_weight_kg(form: Mapping[str, Any]) -> float | None:
    """Read a form's weight in kilograms from the shared Pokémon data."""
    for key in ("weight_kg", "weightkg"):
        value = form.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            weight = float(value)
            if math.isfinite(weight) and weight >= 0:
                return weight
    return None


def _damage_stat_keys(
    move: Mapping[str, Any],
    category: str,
) -> tuple[str, str]:
    """Return the attacking and defending stat keys for a damaging move."""
    move_name = str(move.get("api_name") or "").casefold()
    attack_key, defense_key = (
        ("atk", "def") if category == "physical" else ("spa", "spd")
    )

    if move_name in USER_DEFENSE_AS_ATTACK_MOVES:
        attack_key = "def"
    if move_name in TARGET_DEFENSE_AS_SPECIAL_DEFENSE_MOVES:
        defense_key = "def"

    return attack_key, defense_key


def _shell_sidearm_category(
    attacker_stats: Mapping[str, int],
    defender_stats: Mapping[str, int],
    attacker_stat_stages: Mapping[str, int] | None,
    defender_stat_stages: Mapping[str, int] | None,
) -> str | None:
    """Resolve Shell Side Arm's category from the two unmodified damage bases.

    Showdown compares the physical and special base-damage values using the
    user's Attack/Sp. Atk and the target's Defense/Sp. Def. Only stat stages
    participate in this choice; abilities, held items, burn, screens and
    other damage modifiers do not. An exact tie is intentionally returned as
    ``None`` so the caller can preserve the move's 50/50 category choice.
    """
    attack = _battle_stat(attacker_stats, "atk", attacker_stat_stages)
    special_attack = _battle_stat(attacker_stats, "spa", attacker_stat_stages)
    defense = _battle_stat(defender_stats, "def", defender_stat_stages)
    special_defense = _battle_stat(defender_stats, "spd", defender_stat_stages)
    constant = (2 * LEVEL / 5 + 2) * 90 / 50
    physical_value = constant * attack / max(1, defense)
    special_value = constant * special_attack / max(1, special_defense)
    if physical_value > special_value:
        return "physical"
    if special_value > physical_value:
        return "special"
    return None


def _power_trick_stat_key(stat_key: str, active: bool) -> str:
    """Map Attack/Defense through an active Power Trick effect."""
    if not active:
        return stat_key
    if stat_key == "atk":
        return "def"
    if stat_key == "def":
        return "atk"
    return stat_key


def _fixed_damage_value(effects: Mapping[str, Any]) -> int | None:
    """Resolve fixed-damage metadata used by level-based moves."""
    value = effects.get("fixed_damage")
    if value == "level":
        return LEVEL
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if math.isfinite(float(value)) and value >= 0:
            return int(value)
    return None


def _max_hp(stats: Mapping[str, int]) -> int:
    """Return a valid maximum HP value from a calculated stat mapping."""
    try:
        return max(1, int(stats.get("hp", 1)))
    except (TypeError, ValueError):
        return 1


def _current_hp(value: int | None, maximum: int) -> int:
    """Clamp an optional current HP input to the Pokémon's maximum HP."""
    if value is None:
        return maximum
    try:
        return max(0, min(maximum, int(value)))
    except (TypeError, ValueError):
        return maximum


def _hp_dependent_damage_value(
    move: Mapping[str, Any],
    attacker_current_hp: int,
    defender_current_hp: int,
) -> tuple[bool, int | None]:
    """Resolve supported fixed/current-HP damage callbacks.

    The boolean distinguishes an unsupported callback from a supported move
    whose result is legitimately zero (for example Endeavor when the target
    is already at or below the user's current HP).
    """
    move_name = str(move.get("api_name") or "").casefold()
    if move_name in {"superfang", "naturesmadness", "ruination"}:
        return True, max(1, defender_current_hp // 2)
    if move_name == "endeavor":
        return True, max(0, defender_current_hp - attacker_current_hp)
    if move_name == "finalgambit":
        return True, max(0, attacker_current_hp)
    return False, None


def _counter_damage_value(
    move: Mapping[str, Any],
    attacker_side: Mapping[str, Any],
) -> tuple[bool, int | None]:
    """Resolve Counter/Mirror Coat/Metal Burst/Comeuppance when history exists."""
    move_name = str(move.get("api_name") or "").casefold()
    if move_name not in {"counter", "mirrorcoat", "metalburst", "comeuppance"}:
        return False, None
    raw_damage = next(
        (
            attacker_side.get(key)
            for key in (
                "last_damage_taken",
                "damage_taken_last_hit",
                "counter_damage",
            )
            if attacker_side.get(key) is not None
        ),
        None,
    )
    try:
        damage_taken = max(0, int(raw_damage))
    except (TypeError, ValueError):
        return False, None
    incoming_category = str(
        attacker_side.get("last_damage_category")
        or attacker_side.get("damage_category")
        or ""
    ).casefold()
    if move_name == "counter" and incoming_category not in {"", "physical"}:
        return True, 0
    if move_name == "mirrorcoat" and incoming_category not in {"", "special"}:
        return True, 0
    multiplier = 2.0 if move_name in {"counter", "mirrorcoat"} else 1.5
    return True, max(1, math.floor(damage_taken * multiplier))


def _dynamic_move_power(
    move: Mapping[str, Any],
    attacker_form: Mapping[str, Any],
    defender_form: Mapping[str, Any],
    attacker_stats: Mapping[str, int],
    defender_stats: Mapping[str, int],
    attacker_stat_stages: Mapping[str, int] | None,
    defender_stat_stages: Mapping[str, int] | None,
    *,
    attacker_tailwind: bool = False,
    defender_tailwind: bool = False,
    attacker_current_hp: int | None = None,
    defender_current_hp: int | None = None,
    attacker_side: Mapping[str, Any] | None = None,
    defender_side: Mapping[str, Any] | None = None,
    attacker_item: str | None = None,
    defender_item: str | None = None,
    attacker_burned: bool = False,
    move_hit_index: int = 0,
) -> int | None:
    """Resolve move powers whose value is not a fixed number.

    The calculator has no complete turn-history model.  State-dependent
    callbacks therefore read explicit, optional values from the attacker and
    defender side mappings.  When such a value is not supplied, the neutral
    first-use state is used (for example, first Rollout hit, no status, and no
    previous fainted allies). Moves that genuinely have no meaningful power
    without additional data, such as Spit Up without Stockpile, still return
    ``None``. Beat Up uses the active Pokémon's base Attack as a fallback for
    party slots that have not been entered in the team picker.
    """
    move_name = str(move.get("api_name") or "").casefold()
    attacker_side = attacker_side if isinstance(attacker_side, Mapping) else {}
    defender_side = defender_side if isinstance(defender_side, Mapping) else {}
    try:
        move_hit_index = max(0, int(move_hit_index))
    except (TypeError, ValueError):
        move_hit_index = 0
    base_power = move.get("power")
    if not isinstance(base_power, (int, float)) or isinstance(base_power, bool):
        base_power = None

    attacker_max_hp = _max_hp(attacker_stats)
    defender_max_hp = _max_hp(defender_stats)
    attacker_hp = _current_hp(attacker_current_hp, attacker_max_hp)
    defender_hp = _current_hp(defender_current_hp, defender_max_hp)

    if move_name == "fling":
        if not _fling_is_available(
            attacker_item,
            attacker_side,
            attacker_side.get("ability"),
        ):
            return None
        return _fling_power(attacker_item, attacker_side)

    if move_name == "beatup":
        party_base_attacks = attacker_side.get("party_base_attacks")
        base_attack = None
        if isinstance(party_base_attacks, (list, tuple)) and move_hit_index < len(party_base_attacks):
            try:
                base_attack = max(0, int(party_base_attacks[move_hit_index]))
            except (TypeError, ValueError):
                base_attack = None
        # The visible Beat Up counter is independent of how many Pokémon have
        # already been entered in the team picker. If a selected team does not
        # provide enough base-Attack values for the chosen number of hits, use
        # the active Pokémon as a neutral placeholder for the missing slots.
        if base_attack is None:
            base_stats = attacker_form.get("base_stats") or {}
            try:
                base_attack = max(0, int(base_stats.get("atk", 0)))
            except (TypeError, ValueError):
                return None
        return 5 + base_attack // 10

    if move_name == "spitup":
        stockpile_count = max(
            0,
            min(3, _side_int(attacker_side, "stockpile_count", "stockpile")),
        )
        return 100 * stockpile_count if stockpile_count else None

    if move_name == "triplekick":
        return (10, 20, 30)[min(move_hit_index, 2)]

    if move_name == "tripleaxel":
        return (20, 40, 60)[min(move_hit_index, 2)]

    if move_name == "watershuriken":
        ability = str(attacker_side.get("ability") or "").casefold()
        form_name = str(attacker_form.get("api_name") or "").casefold()
        if ability == "battle-bond" or form_name in {
            "greninja-ash",
            "greninja-battle-bond",
        }:
            return 20

    if move_name == "rollout":
        rollout_count = max(
            1,
            min(5, _side_int(attacker_side, "rollout_count", "consecutive_hits", default=1)),
        )
        power = 30 * (2 ** (rollout_count - 1))
        if _side_bool(attacker_side, "defense_curl", "rollout_defense_curl"):
            power *= 2
        return power

    if move_name == "furycutter":
        cutter_count = max(
            1,
            min(4, _side_int(attacker_side, "fury_cutter_count", "consecutive_hits", default=1)),
        )
        return min(160, 40 * (2 ** (cutter_count - 1)))

    if move_name in {"storedpower", "powertrip"}:
        positive_stages = sum(
            max(0, int(value))
            for value in (attacker_stat_stages or {}).values()
            if isinstance(value, (int, float)) and not isinstance(value, bool)
        )
        return 20 + (20 * positive_stages)

    attacker_status = attacker_side.get("status")
    defender_status = defender_side.get("status")
    attacker_has_status = _status_is_active(attacker_status) or attacker_burned
    defender_has_status = _status_is_nonvolatile(defender_status)
    defender_poisoned = _status_is_poisoned(defender_status)

    if move_name == "facade" and attacker_has_status:
        return int(base_power or 0) * 2
    if move_name in {"revenge", "avalanche"} and _side_bool(attacker_side, "was_hit_this_turn", "attacker_was_hit"):
        return int(base_power or 0) * 2
    if move_name == "knockoff":
        return int(base_power or 0) * _knock_off_power_multiplier(
            defender_item,
            defender_form,
        )
    if move_name == "acrobatics":
        held_item = attacker_item not in {None, "", "none"}
        return int(base_power or 0) * (1.0 if held_item else 2.0)
    if move_name == "payback" and _side_bool(attacker_side, "moved_after_target", "moved_second"):
        return int(base_power or 0) * 2
    if move_name == "assurance" and _side_bool(defender_side, "damaged_this_turn", "target_damaged_this_turn"):
        return int(base_power or 0) * 2
    if move_name == "venoshock" and defender_poisoned:
        return int(base_power or 0) * 2
    if move_name == "hex" and defender_has_status:
        return int(base_power or 0) * 2
    if move_name == "round" and (
        _side_bool(attacker_side, "round_chain")
        or _side_int(attacker_side, "round_users") > 1
    ):
        return 120
    if move_name == "echoedvoice":
        turns = max(1, min(5, _side_int(attacker_side, "echoed_voice_turns", default=1)))
        return int(base_power or 0) * turns
    if move_name == "retaliate" and _side_bool(
        attacker_side,
        "ally_fainted_last_turn",
        "party_member_fainted_last_turn",
    ):
        return int(base_power or 0) * 2
    if move_name in {"waterpledge", "firepledge", "grasspledge"} and attacker_side.get("pledge_combo"):
        return 150
    if move_name == "fusionflare" and str(attacker_side.get("previous_move") or "").casefold() == "fusionbolt":
        return int(base_power or 0) * 2
    if move_name == "fusionbolt" and str(attacker_side.get("previous_move") or "").casefold() == "fusionflare":
        return int(base_power or 0) * 2
    if move_name in {"stompingtantrum", "temperflare"} and _side_bool(attacker_side, "last_move_failed"):
        return int(base_power or 0) * 2
    if move_name in {"boltbeak", "fishiousrend"} and _side_bool(attacker_side, "moved_first"):
        return int(base_power or 0) * 2
    if move_name == "lashout" and _side_bool(attacker_side, "stat_lowered_this_turn"):
        return int(base_power or 0) * 2
    if move_name == "barbbarrage" and defender_poisoned:
        return int(base_power or 0) * 2
    if move_name == "infernalparade" and defender_has_status:
        return int(base_power or 0) * 2
    if move_name == "terablast" and _side_bool(attacker_side, "terastallized"):
        if str(attacker_side.get("tera_type") or "").casefold() == "stellar":
            return 100
    if move_name == "lastrespects":
        fainted_allies = max(0, min(100, _side_int(attacker_side, "fainted_allies")))
        return 50 + (50 * fainted_allies)
    if move_name == "ragefist":
        hits_taken = max(0, min(6, _side_int(attacker_side, "rage_fist_hits", "hits_taken")))
        return 50 + (50 * hits_taken)

    if move_name in {"waterspout", "eruption", "dragonenergy"}:
        return max(1, math.floor(150 * attacker_hp / attacker_max_hp))

    if move_name in {"flail", "reversal"}:
        # Champions uses X = floor(current HP * 48 / max HP), with the
        # thresholds present in the imported Showdown callback description.
        x = math.floor(attacker_hp * 48 / attacker_max_hp)
        if x <= 1:
            return 200
        if x <= 4:
            return 150
        if x <= 9:
            return 100
        if x <= 16:
            return 80
        if x <= 32:
            return 40
        return 20

    if move_name == "crushgrip":
        return max(1, math.floor(120 * defender_hp / defender_max_hp))
    if move_name == "hardpress":
        return max(1, math.floor(100 * defender_hp / defender_max_hp))

    if move_name == "brine":
        base_power = move.get("power")
        if not isinstance(base_power, (int, float)) or isinstance(base_power, bool):
            return None
        return int(base_power) * (2 if defender_hp <= defender_max_hp / 2 else 1)

    if move_name in {"lowkick", "grassknot"}:
        target_weight = _form_weight_kg(defender_form)
        if target_weight is None:
            return None
        if target_weight < 10:
            return 20
        if target_weight < 25:
            return 40
        if target_weight < 50:
            return 60
        if target_weight < 100:
            return 80
        if target_weight < 200:
            return 100
        return 120

    if move_name in {"heavyslam", "heatcrash"}:
        attacker_weight = _form_weight_kg(attacker_form)
        defender_weight = _form_weight_kg(defender_form)
        if (
            attacker_weight is None
            or defender_weight is None
            or attacker_weight <= 0
            or defender_weight <= 0
        ):
            return None
        ratio = math.floor(attacker_weight / defender_weight)
        if ratio >= 5:
            return 120
        if ratio >= 4:
            return 100
        if ratio >= 3:
            return 80
        if ratio >= 2:
            return 60
        return 40

    if move_name == "electroball":
        attacker_speed = _battle_stat(
            attacker_stats,
            "spe",
            attacker_stat_stages,
            minimum=0,
        )
        defender_speed = _battle_stat(
            defender_stats,
            "spe",
            defender_stat_stages,
            minimum=0,
        )
        if attacker_tailwind:
            attacker_speed *= 2
        if defender_tailwind:
            defender_speed *= 2
        if defender_speed <= 0:
            return 40
        ratio = math.floor(attacker_speed / defender_speed)
        if ratio >= 4:
            return 150
        if ratio >= 3:
            return 120
        if ratio >= 2:
            return 80
        if ratio >= 1:
            return 60
        return 40

    if move_name == "gyroball":
        attacker_speed = _battle_stat(
            attacker_stats,
            "spe",
            attacker_stat_stages,
            minimum=0,
        )
        defender_speed = _battle_stat(
            defender_stats,
            "spe",
            defender_stat_stages,
            minimum=0,
        )
        if attacker_tailwind:
            attacker_speed *= 2
        if defender_tailwind:
            defender_speed *= 2
        if attacker_speed <= 0:
            return 1
        return min(150, math.floor(25 * defender_speed / attacker_speed) + 1)

    # The imported callback metadata also marks several moves whose current
    # base power is already the correct neutral value.  Returning that value
    # keeps them calculable while the optional state above can activate their
    # enhanced form when the caller supplies it.
    return int(base_power) if base_power is not None else None


def _dynamic_stack_multiplier(
    move: Mapping[str, Any],
    power: float | int,
    attacker_side: Mapping[str, Any],
    attacker_stat_stages: Mapping[str, int] | None = None,
) -> float | None:
    """Return the visible stack multiplier for supported dynamic powers.

    The damage formula already uses the resolved dynamic power. This value is
    only an explanatory factor for the detail view, so it must never be
    multiplied into the damage a second time.
    """
    move_name = str(move.get("api_name") or "").casefold()
    base_power = move.get("power")
    if move_name in {"lastrespects", "ragefist", "furycutter"}:
        if not isinstance(base_power, (int, float)) or isinstance(base_power, bool) or base_power <= 0:
            return None
        return float(power) / float(base_power)
    if move_name == "spitup":
        stockpile_count = max(
            0,
            min(3, _side_int(attacker_side, "stockpile_count", "stockpile")),
        )
        return float(stockpile_count) if stockpile_count else None
    if move_name in {"storedpower", "powertrip"}:
        if not isinstance(base_power, (int, float)) or isinstance(base_power, bool) or base_power <= 0:
            return None
        positive_stages = sum(
            max(0, int(value))
            for value in (attacker_stat_stages or {}).values()
            if isinstance(value, (int, float)) and not isinstance(value, bool)
        )
        return 1.0 + float(positive_stages)
    return None


def _dynamic_power_variants(
    move: Mapping[str, Any],
    attacker_form: Mapping[str, Any],
    defender_form: Mapping[str, Any],
    attacker_stats: Mapping[str, int],
    defender_stats: Mapping[str, int],
    attacker_stat_stages: Mapping[str, int] | None,
    defender_stat_stages: Mapping[str, int] | None,
    *,
    attacker_tailwind: bool = False,
    defender_tailwind: bool = False,
    attacker_current_hp: int | None = None,
    defender_current_hp: int | None = None,
    attacker_side: Mapping[str, Any] | None = None,
    defender_side: Mapping[str, Any] | None = None,
    attacker_item: str | None = None,
    defender_item: str | None = None,
    attacker_burned: bool = False,
    move_hit_index: int = 0,
) -> tuple[tuple[float, float], ...]:
    """Return possible powers and probabilities for one individual hit."""
    power = _dynamic_move_power(
        move,
        attacker_form,
        defender_form,
        attacker_stats,
        defender_stats,
        attacker_stat_stages,
        defender_stat_stages,
        attacker_tailwind=attacker_tailwind,
        defender_tailwind=defender_tailwind,
        attacker_current_hp=attacker_current_hp,
        defender_current_hp=defender_current_hp,
        attacker_side=attacker_side,
        defender_side=defender_side,
        attacker_item=attacker_item,
        defender_item=defender_item,
        attacker_burned=attacker_burned,
        move_hit_index=move_hit_index,
    )
    if power is None:
        return ()
    move_name = str(move.get("api_name") or "").casefold()
    if move_name == "ficklebeam":
        return ((float(power), 0.7), (float(power) * 2, 0.3))
    return ((float(power), 1.0),)


def type_effectiveness(
    move_type: str,
    defender_types: list[str] | tuple[str, ...],
    *,
    attacker_ability: str | None = None,
    defender_ability: str | None = None,
    defender_item: str | None = None,
    gravity: bool = False,
    move_properties: set[str] | None = None,
    move_name: str | None = None,
    defender_at_full_hp: bool = True,
) -> float:
    """Return the combined type multiplier for a move against a Pokémon."""
    move_type = str(move_type or "normal").casefold()
    normalized_move_name = str(move_name or "").casefold()
    chart = TYPE_EFFECTIVENESS.get(move_type, {})
    if move_type == "ground" and not gravity:
        if defender_ability in {"levitate", "eelevate"} or defender_item in AIR_BALLOON_ITEMS:
            return 0.0
    if move_properties is not None:
        if defender_ability == "soundproof" and "sound" in move_properties:
            return 0.0
        if defender_ability == "bulletproof" and move_properties & {"bullet", "ball", "bomb"}:
            return 0.0
    if defender_ability in {"flash-fire", "well-baked-body"} and move_type == "fire":
        return 0.0
    if defender_ability == "dry-skin" and move_type == "water":
        return 0.0
    absorbed_type = ABSORBING_ABILITIES.get(defender_ability)
    if absorbed_type == move_type:
        return 0.0
    result = 1.0
    for defending_type in defender_types:
        normalized_defending_type = str(defending_type).casefold()
        if (
            attacker_ability == "scrappy"
            and move_type in {"normal", "fighting"}
            and normalized_defending_type == "ghost"
        ):
            # Scrappy removes only the Ghost immunity; it does not make the
            # move super effective, so this matchup becomes neutral.
            continue
        if move_type == "ground" and gravity and normalized_defending_type == "flying":
            result *= 1.0
        else:
            if normalized_move_name == "freezedry" and normalized_defending_type == "water":
                result *= 2.0
            else:
                result *= chart.get(normalized_defending_type, 1.0)
            if normalized_move_name == "flyingpress":
                result *= TYPE_EFFECTIVENESS.get("flying", {}).get(normalized_defending_type, 1.0)
    if result > 0 and defender_ability == "wonder-guard" and result <= 1:
        return 0.0
    if result > 0 and defender_ability == "tera-shell" and defender_at_full_hp:
        result = min(result, 0.5)
    return result


def _entry_hazard_damage(
    defender_form: Mapping[str, Any],
    max_hp: int,
    defender_ability: str | None,
    defender_item: str | None,
    gravity: bool,
    defender_side: Mapping[str, Any],
) -> tuple[int, tuple[tuple[str, int], ...]]:
    """Return one switch-in's Stealth Rock and Spikes damage.

    Hazards are applied once, before the first simulated attack.  The local
    data uses the standard formulas: Stealth Rock is Rock damage divided by
    eight, while one, two, and three Spikes layers deal 1/8, 1/6, and 1/4.
    Heavy-Duty Boots and Magic Guard prevent the damage; Gravity and Iron Ball
    make a normally airborne Pokémon eligible for Spikes.
    """
    if max_hp <= 0 or defender_item in HEAVY_DUTY_BOOTS_ITEMS:
        return 0, ()
    if defender_ability == "magic-guard":
        return 0, ()

    defender_types = [str(value).casefold() for value in defender_form.get("types", [])]
    total = 0
    details: list[tuple[str, int]] = []

    if defender_side.get("stealth_rock"):
        rock_effectiveness = type_effectiveness("rock", defender_types)
        if rock_effectiveness > 0:
            damage = math.floor(max_hp * rock_effectiveness / 8)
            damage = max(1, damage)
            total += damage
            details.append(("stealth_rock", damage))

    try:
        spikes = max(0, min(3, int(defender_side.get("spikes", 0))))
    except (TypeError, ValueError):
        spikes = 0
    grounded = _is_grounded(
        defender_form,
        defender_ability,
        defender_item,
        gravity,
    )
    if spikes and grounded:
        denominator = {1: 8, 2: 6, 3: 4}[spikes]
        damage = max(1, math.floor(max_hp / denominator))
        total += damage
        details.append(("spikes", damage))

    return min(max_hp, total), tuple(details)


def calculate_effectiveness(
    move: Mapping[str, Any],
    attacker_form: Mapping[str, Any],
    defender_form: Mapping[str, Any],
    *,
    attacker_ability: str | None = None,
    defender_ability: str | None = None,
    attacker_item: str | None = None,
    defender_item: str | None = None,
    field_modifiers: Mapping[str, Any] | None = None,
    defender_at_full_hp: bool = True,
) -> float:
    """Return the displayed type-effectiveness multiplier for one move.

    This deliberately resolves field-dependent move types in the same way as
    ``calculate_damage_rolls`` so the compact ``×2``/``×0.5`` indicator in
    the UI cannot drift away from the actual damage calculation.
    """
    attacker_ability = _calculation_ability(attacker_ability)
    defender_ability = _effective_defender_ability(
        attacker_ability,
        _calculation_ability(defender_ability),
    )
    effects = _move_effects(move)
    field = field_modifiers if isinstance(field_modifiers, Mapping) else {}
    terrain = _field_id(field.get("terrain"))
    weather = _field_id(field.get("weather"))
    room = _field_id(field.get("room"))
    gravity = bool(field.get("gravity"))
    magic_room = room == "magic-room"
    effective_attacker_item = None if magic_room else attacker_item
    effective_defender_item = None if magic_room else defender_item
    attacker_side = dict(_field_side(field, "attacker_side"))
    attacker_side.setdefault("ability", attacker_ability)
    move_name = str(move.get("api_name") or "").casefold()
    if move_name == "poltergeist" and str(effective_defender_item or "").casefold() in {"", "none", "null"}:
        return 0.0
    if move_name == "fling" and not _fling_is_available(
        effective_attacker_item,
        attacker_side,
        attacker_ability,
    ):
        return 0.0
    attacker_grounded = _is_grounded(
        attacker_form,
        attacker_ability,
        effective_attacker_item,
        gravity,
    )
    weather_for_attacker = (
        None
        if _utility_umbrella_active(effective_attacker_item, magic_room)
        or _weather_is_suppressed(attacker_ability, defender_ability)
        else weather
    )
    if attacker_ability == "mega-sol" and not _weather_is_suppressed(
        attacker_ability,
        defender_ability,
    ):
        weather_for_attacker = "sun"

    move_type, _ = _resolve_move_type(
        move,
        attacker_ability,
        terrain,
        weather_for_attacker,
        attacker_grounded,
        attacker_form,
        attacker_side,
    )

    if effects.get("fixed_damage") is not None or effects.get("dynamic_damage"):
        # Fixed/current-HP callbacks do not use the type chart, but defensive
        # immunities such as Flash Fire, Dry Skin, Soundproof, and Bulletproof
        # still prevent the move from dealing damage.
        if _defender_ability_blocks_move(defender_ability, move, move_type):
            return 0.0
        if defender_ability == "wonder-guard":
            return type_effectiveness(
                move_type,
                list(defender_form.get("types") or []),
                attacker_ability=attacker_ability,
                defender_item=effective_defender_item,
                gravity=gravity,
                move_name=move_name,
            )
        fixed_type_effectiveness = type_effectiveness(
            move_type,
            list(defender_form.get("types") or []),
            attacker_ability=attacker_ability,
            defender_ability=defender_ability,
            defender_item=effective_defender_item,
            gravity=gravity,
            move_properties=_move_properties(move),
            move_name=move_name,
            defender_at_full_hp=defender_at_full_hp,
        )
        return 0.0 if fixed_type_effectiveness <= 0 else 1.0

    return type_effectiveness(
        move_type,
        list(defender_form.get("types") or []),
        attacker_ability=attacker_ability,
        defender_ability=defender_ability,
        defender_item=effective_defender_item,
        gravity=gravity,
        move_properties=_move_properties(move),
        move_name=move_name,
        defender_at_full_hp=defender_at_full_hp,
    )


def _structured_outgoing_item_multiplier(
    item_id: str | None,
    side: Mapping[str, Any] | None,
    category: str,
    move_type: str,
    effectiveness: float,
) -> float | None:
    """Evaluate the supported, imported outgoing-damage rules.

    None means the record/rule is absent or not supported; keep the legacy
    calculation for such callers and effects. New/changed complex rules are
    separately flagged by the data-update mechanic review. Do not mix the
    legacy multiplier with a successfully evaluated structured rule.
    """
    record = _side_item_record(side, item_id)
    mechanics = record.get("mechanics") if record is not None else None
    if not isinstance(mechanics, Mapping) or mechanics.get("status") != "structured":
        return None
    rules = mechanics.get("rules")
    if not isinstance(rules, list):
        return None
    relevant = [rule for rule in rules if isinstance(rule, Mapping)
                and rule.get("type") == "damage-multiplier"
                and rule.get("target") == "outgoing-damage"]
    if not relevant:
        return None
    # The current catalog has one such rule per item. Multiple rules or
    # unfamiliar conditions require review rather than guessing stacking.
    if len(relevant) != 1:
        return None
    rule = relevant[0]
    if rule.get("trigger") != "modify-damage":
        return None
    if set(rule) - {"type", "trigger", "target", "multiplier", "conditions"}:
        return None
    conditions = rule.get("conditions", {})
    if not isinstance(conditions, Mapping) or set(conditions) - {
        "move_categories", "move_types", "requires_super_effective",
    }:
        return None
    for key in ("move_categories", "move_types"):
        if key in conditions and (not isinstance(conditions[key], list)
                                  or not all(isinstance(v, str) for v in conditions[key])):
            return None
    if "requires_super_effective" in conditions and type(conditions["requires_super_effective"]) is not bool:
        return None
    fraction = rule.get("multiplier")
    if (not isinstance(fraction, Mapping) or set(fraction) != {"numerator", "denominator"}
            or type(fraction["numerator"]) is not int or type(fraction["denominator"]) is not int
            or fraction["numerator"] <= 0 or fraction["denominator"] <= 0):
        return None
    if ("move_categories" in conditions and category not in conditions["move_categories"]
            or "move_types" in conditions and move_type not in conditions["move_types"]
            or conditions.get("requires_super_effective") and effectiveness <= 1):
        return 1.0
    return fraction["numerator"] / fraction["denominator"]


def _attack_item_multiplier(item_id: str | None, category: str) -> float:
    if item_id == "choice-band" and category == "physical":
        return 1.5
    if item_id == "choice-specs" and category == "special":
        return 1.5
    if item_id == "muscle-band" and category == "physical":
        return 1.1
    if item_id == "wise-glasses" and category == "special":
        return 1.1
    return 1.0


def _ability_attack_multiplier(
    ability_id: str | None,
    category: str,
    move_type: str,
    move: Mapping[str, Any] | None = None,
    *,
    weather: str | None = None,
    attacker_current_hp: int | None = None,
    attacker_max_hp: int | None = None,
    effectiveness: float = 1.0,
    defender_side: Mapping[str, Any] | None = None,
    attacker_side: Mapping[str, Any] | None = None,
) -> float:
    multiplier = 1.0
    properties = _move_properties(move or {})
    if move is not None and _move_is_contact(move, category):
        properties.add("contact")
    if ability_id in {"huge-power", "pure-power"} and category == "physical":
        multiplier *= 2.0
    if ability_id in {"hustle", "gorilla-tactics"} and category == "physical":
        multiplier *= 1.5
    if ability_id == "water-bubble":
        multiplier *= 2.0 if move_type == "water" else 1.0
    if ability_id == "dragons-maw" and move_type == "dragon":
        multiplier *= 1.5
    if ability_id == "fire-mane" and move_type == "fire":
        multiplier *= 1.5
    if ability_id == "steelworker" and move_type == "steel":
        multiplier *= 1.5
    if ability_id == "rocky-payload" and move_type == "rock":
        multiplier *= 1.5
    if ability_id == "transistor" and move_type == "electric":
        multiplier *= 1.3
    if ability_id == "tough-claws" and "contact" in properties:
        multiplier *= 1.3
    if ability_id == "mega-launcher" and properties & {"pulse", "aura"}:
        multiplier *= 1.5
    if ability_id == "iron-fist" and "punch" in properties:
        multiplier *= 1.2
    if ability_id == "strong-jaw" and "bite" in properties:
        multiplier *= 1.5
    if ability_id == "sharpness" and "slicing" in properties:
        multiplier *= 1.5
    if ability_id == "sand-force" and weather == "sand" and move_type in {"rock", "ground", "steel"}:
        multiplier *= 1.3
    if ability_id == "solar-power" and weather == "sun" and category == "special":
        multiplier *= 1.5
    if (
        ability_id in {"blaze", "overgrow", "torrent", "swarm"}
        and attacker_current_hp is not None
        and attacker_max_hp
        and attacker_current_hp * 3 <= attacker_max_hp
        and move_type
        == {
            "blaze": "fire",
            "overgrow": "grass",
            "torrent": "water",
            "swarm": "bug",
        }[ability_id]
    ):
        multiplier *= 1.5
    if ability_id == "neuroforce" and effectiveness > 1:
        multiplier *= 1.25
    move_name = str((move or {}).get("api_name") or "").casefold()
    if (
        ability_id == "reckless"
        and move is not None
        and (move_name in RECKLESS_RECOIL_MOVES or _move_recoil_fraction(move))
    ):
        multiplier *= 1.2
    if ability_id == "stakeout" and defender_side and defender_side.get("switch_out"):
        multiplier *= 2.0
    if ability_id == "punk-rock" and "sound" in properties:
        multiplier *= 1.3
    if (
        ability_id == "flash-fire"
        and move_type == "fire"
        and attacker_side
        and attacker_side.get("flash_fire_boost")
    ):
        multiplier *= 1.5
    return multiplier


def _ability_damage_multiplier(
    ability_id: str | None,
    category: str,
    move_type: str,
    effectiveness: float,
    move: Mapping[str, Any] | None = None,
    *,
    defender_at_full_hp: bool = False,
    terrain: str | None = None,
) -> float:
    multiplier = 1.0
    if ability_id == "thick-fat" and move_type in {"fire", "ice"}:
        multiplier *= 0.5
    if ability_id == "fur-coat" and category == "physical":
        multiplier *= 0.5
    if ability_id == "grass-pelt" and terrain == "grassy" and category == "physical":
        multiplier *= 2 / 3
    if ability_id in {"filter", "solid-rock", "prism-armor"} and effectiveness > 1:
        multiplier *= 0.75
    if ability_id in {"multiscale", "shadow-shield"} and defender_at_full_hp:
        multiplier *= 0.5
    if ability_id == "water-bubble" and move_type == "fire":
        multiplier *= 0.5
    if ability_id == "dry-skin" and move_type == "fire":
        multiplier *= 1.25
    if ability_id == "heatproof" and move_type == "fire":
        multiplier *= 0.5
    if ability_id == "ice-scales" and category == "special":
        multiplier *= 0.5
    if ability_id == "purifying-salt" and move_type == "ghost":
        multiplier *= 0.5
    if ability_id == "fluffy":
        if move_type == "fire":
            multiplier *= 2.0
        if move is not None and _move_is_contact(move, category):
            multiplier *= 0.5
    if ability_id == "aura-guard" and move is not None and _move_is_contact(move, category):
        multiplier *= 0.5
    if ability_id == "punk-rock" and move is not None and "sound" in _move_properties(move):
        multiplier *= 0.5
    if ability_id == "wonder-guard" and 0 < effectiveness <= 1:
        multiplier *= 0.0
    return multiplier


def calculate_damage_range(
    move: Mapping[str, Any],
    attacker_form: Mapping[str, Any],
    defender_form: Mapping[str, Any],
    attacker_stats: Mapping[str, int],
    defender_stats: Mapping[str, int],
    *,
    attacker_ability: str | None = None,
    defender_ability: str | None = None,
    attacker_item: str | None = None,
    defender_item: str | None = None,
    attacker_stat_stages: Mapping[str, int] | None = None,
    defender_stat_stages: Mapping[str, int] | None = None,
    attacker_burned: bool = False,
    defender_at_full_hp: bool = True,
    attacker_current_hp: int | None = None,
    defender_current_hp: int | None = None,
    battle_mode: str = "doubles",
    field_modifiers: Mapping[str, Any] | None = None,
    critical_hit: bool = False,
    critical_hit_count: int | None = None,
    selected_hit_count: int | None = None,
) -> tuple[int, int] | None:
    outcomes = calculate_damage_outcomes(
        move,
        attacker_form,
        defender_form,
        attacker_stats,
        defender_stats,
        attacker_ability=attacker_ability,
        defender_ability=defender_ability,
        attacker_item=attacker_item,
        defender_item=defender_item,
        attacker_stat_stages=attacker_stat_stages,
        defender_stat_stages=defender_stat_stages,
        attacker_burned=attacker_burned,
        defender_at_full_hp=defender_at_full_hp,
        attacker_current_hp=attacker_current_hp,
        defender_current_hp=defender_current_hp,
        battle_mode=battle_mode,
        field_modifiers=field_modifiers,
        critical_hit=critical_hit,
        critical_hit_count=critical_hit_count,
        selected_hit_count=selected_hit_count,
    )
    if not outcomes:
        return None
    damages = [damage for damage, _probability in outcomes]
    return min(damages), max(damages)


def calculate_damage_rolls(
    move: Mapping[str, Any],
    attacker_form: Mapping[str, Any],
    defender_form: Mapping[str, Any],
    attacker_stats: Mapping[str, int],
    defender_stats: Mapping[str, int],
    *,
    attacker_ability: str | None = None,
    defender_ability: str | None = None,
    attacker_item: str | None = None,
    defender_item: str | None = None,
    attacker_stat_stages: Mapping[str, int] | None = None,
    defender_stat_stages: Mapping[str, int] | None = None,
    attacker_burned: bool = False,
    defender_at_full_hp: bool = True,
    attacker_current_hp: int | None = None,
    defender_current_hp: int | None = None,
    battle_mode: str = "doubles",
    field_modifiers: Mapping[str, Any] | None = None,
    critical_hit: bool = False,
    move_hit_index: int = 0,
    power_override: float | None = None,
    category_override: str | None = None,
    parental_bond_second_hit: bool = False,
    _allow_multi_hit: bool = False,
    _multiplier_details: list[tuple[str, float]] | None = None,
) -> tuple[int, ...] | None:
    """Calculate the 16 standard damage rolls for one hit.

    The current implementation includes spread reduction in doubles, fixed
    level-based damage, weight- and speed-based power, defense-based moves,
    manual and always-critical moves, current-HP-dependent power/fixed damage, Helping Hand, Friend Guard, Reflect, Light Screen,
    Aurora Veil, Protect and their move/ability exceptions, and the
    damage-relevant terrain, weather, room, Gravity, and switching-target
    effects supplied through ``field_modifiers``. The calculation also
    resolves the supported move-group, HP/weather-threshold, critical-hit,
    immunity, and defensive-damage abilities. Multi-hit moves are intentionally
    handled by ``calculate_damage_outcomes``; the private ``_allow_multi_hit``
    flag is used by that helper to calculate one hit at a time.
    """
    attacker_ability = _calculation_ability(attacker_ability)
    defender_ability = _effective_defender_ability(
        attacker_ability,
        _calculation_ability(defender_ability),
    )
    effects = _move_effects(move)
    attacker_max_hp = _max_hp(attacker_stats)
    defender_max_hp = _max_hp(defender_stats)
    attacker_hp = _current_hp(attacker_current_hp, attacker_max_hp)
    defender_hp = _current_hp(defender_current_hp, defender_max_hp)
    defender_is_at_full_hp = bool(defender_at_full_hp and defender_hp >= defender_max_hp)

    field = field_modifiers if isinstance(field_modifiers, Mapping) else {}
    terrain = _field_id(field.get("terrain"))
    weather = _field_id(field.get("weather"))
    room = _field_id(field.get("room"))
    gravity = bool(field.get("gravity"))
    attacker_side = _field_side(field, "attacker_side")
    defender_side = _field_side(field, "defender_side")
    dynamic_attacker_side = dict(attacker_side)
    dynamic_attacker_side.setdefault("ability", attacker_ability)
    attacker_burned = bool(attacker_burned or _status_is_burned(attacker_side.get("status")))
    attacker_statused = bool(
        attacker_burned or _status_is_active(attacker_side.get("status"))
    )
    defender_statused = _status_is_active(defender_side.get("status"))
    magic_room = room == "magic-room"
    effective_attacker_item = None if magic_room else attacker_item
    effective_defender_item = None if magic_room else defender_item
    attacker_grounded = _is_grounded(
        attacker_form,
        attacker_ability,
        effective_attacker_item,
        gravity,
    )
    defender_grounded = _is_grounded(
        defender_form,
        defender_ability,
        effective_defender_item,
        gravity,
    )

    move_name = str(move.get("api_name") or "").casefold()
    damage_item = None if move_name == "fling" else effective_attacker_item
    if move_name == "poltergeist" and str(effective_defender_item or "").casefold() in {"", "none", "null"}:
        # Poltergeist fails before the damage formula if the target has no
        # held item.  Treating this as a zero-roll result also keeps the KO
        # simulation and the compact effectiveness indicator in sync.
        return tuple(0 for _ in RANDOM_ROLLS)
    if move_name == "fling" and not _fling_is_available(
        effective_attacker_item,
        attacker_side,
        attacker_ability,
    ):
        return tuple(0 for _ in RANDOM_ROLLS)
    category = str(category_override or move.get("category") or "status")
    if move_name == "naturepower":
        category = "special"
    if move_name == "shellsidearm" and category_override is None:
        category = _shell_sidearm_category(
            attacker_stats,
            defender_stats,
            attacker_stat_stages,
            defender_stat_stages,
        ) or "special"
    if move_name == "terablast" and _side_bool(attacker_side, "terastallized"):
        atk_for_tera = _battle_stat(
            attacker_stats,
            "atk",
            attacker_stat_stages,
            minimum=1,
        )
        spa_for_tera = _battle_stat(
            attacker_stats,
            "spa",
            attacker_stat_stages,
            minimum=1,
        )
        category = "physical" if atk_for_tera > spa_for_tera else "special"
    if category not in {"physical", "special"}:
        return None

    weather_for_attacker = (
        None
        if _utility_umbrella_active(effective_attacker_item, magic_room)
        or _weather_is_suppressed(attacker_ability, defender_ability)
        else weather
    )
    weather_for_defender = (
        None
        if _utility_umbrella_active(effective_defender_item, magic_room)
        or _weather_is_suppressed(attacker_ability, defender_ability)
        else weather
    )
    if attacker_ability == "mega-sol" and not _weather_is_suppressed(
        attacker_ability,
        defender_ability,
    ):
        weather_for_attacker = "sun"
    move_type, type_ability_boost = _resolve_move_type(
        move,
        attacker_ability,
        terrain,
        weather_for_attacker,
        attacker_grounded,
        attacker_form,
        attacker_side,
    )
    if move_name == "terablast" and _side_bool(attacker_side, "terastallized"):
        tera_type = str(attacker_side.get("tera_type") or "").casefold().strip()
        if tera_type:
            move_type = tera_type
            type_ability_boost = 1.0

    if (
        effects.get("fixed_damage") is not None
        or effects.get("dynamic_damage")
        or effects.get("one_hit_ko")
    ):
        ohko_move = effects.get("one_hit_ko")
        if ohko_move:
            if (
                defender_ability == "sturdy"
                or (
                    str(ohko_move).casefold() == "ice"
                    and "ice" in {
                        str(value).casefold()
                        for value in defender_form.get("types", [])
                    }
                )
            ):
                return tuple(0 for _ in RANDOM_ROLLS)
            # An OHKO move removes the target's current HP.  This matters for
            # a target that entered damaged or was reduced by an earlier
            # effect; using max HP here would overstate the displayed damage.
            fixed_damage = defender_hp
        else:
            fixed_damage = _fixed_damage_value(effects)
        if fixed_damage is None and effects.get("dynamic_damage"):
            supported, fixed_damage = _hp_dependent_damage_value(
                move,
                attacker_hp,
                defender_hp,
            )
            if not supported:
                supported, fixed_damage = _counter_damage_value(
                    move,
                    attacker_side,
                )
            if not supported:
                return None
        if fixed_damage is None:
            return None
        if _defender_ability_blocks_move(defender_ability, move, move_type):
            return tuple(0 for _ in RANDOM_ROLLS)
        fixed_type_effectiveness = type_effectiveness(
            move_type,
            list(defender_form.get("types") or []),
            attacker_ability=attacker_ability,
            defender_ability=defender_ability,
            defender_item=effective_defender_item,
            gravity=gravity,
            move_properties=_move_properties(move),
            move_name=move_name,
        )
        if fixed_type_effectiveness <= 0:
            return tuple(0 for _ in RANDOM_ROLLS)
        if defender_ability == "wonder-guard" and fixed_type_effectiveness <= 1:
            return tuple(0 for _ in RANDOM_ROLLS)
        protection_multiplier = _protection_damage_multiplier(
            move,
            attacker_ability,
            defender_side,
            category,
        )
        if protection_multiplier == 0:
            return tuple(0 for _ in RANDOM_ROLLS)
        friend_guard_multiplier = 0.75 if defender_side.get("friend_guard") else 1.0
        rivalry_multiplier = _rivalry_multiplier(attacker_side)
        parental_multiplier = 0.25 if parental_bond_second_hit else 1.0
        if ohko_move:
            # OHKO moves set the target's damage to its complete current HP;
            # normal damage modifiers such as STAB, Rivalry and Friend Guard
            # do not scale that value. Protect exceptions still apply.
            friend_guard_multiplier = 1.0
            rivalry_multiplier = 1.0
            parental_multiplier = 1.0
        fixed_roll = max(
            0,
            math.floor(
                fixed_damage
                * parental_multiplier
                * protection_multiplier
                * friend_guard_multiplier
                * rivalry_multiplier
            ),
        )
        return tuple(fixed_roll for _ in RANDOM_ROLLS)

    if (effects.get("multi_hit") or move_name == "beatup") and not _allow_multi_hit:
        return None

    effective_priority = _effective_priority(move, terrain, attacker_grounded)
    if terrain == "psychic" and effective_priority > 0 and defender_grounded:
        return tuple(0 for _ in RANDOM_ROLLS)

    field_dynamic_moves = {
        "solarbeam",
        "solarblade",
        "gravapple",
        "expandingforce",
        "mistyexplosion",
        "risingvoltage",
        "psyblade",
    }
    if power_override is not None:
        power = power_override
    elif move_name == "naturepower":
        _, power = NATURE_POWER_MOVES.get(
            terrain,
            NATURE_POWER_MOVES[None],
        )
    elif effects.get("dynamic_power") and move_name not in field_dynamic_moves:
        power = _dynamic_move_power(
            move,
            attacker_form,
            defender_form,
            attacker_stats,
            defender_stats,
            attacker_stat_stages,
            defender_stat_stages,
            attacker_tailwind=bool(attacker_side.get("tailwind")),
            defender_tailwind=bool(defender_side.get("tailwind")),
            attacker_current_hp=attacker_hp,
            defender_current_hp=defender_hp,
            attacker_side=dynamic_attacker_side,
            defender_side=defender_side,
            attacker_item=effective_attacker_item,
            defender_item=effective_defender_item,
            attacker_burned=attacker_burned,
            move_hit_index=move_hit_index,
        )
    else:
        power = move.get("power")
    if not isinstance(power, (int, float)) or isinstance(power, bool) or power <= 0:
        return None

    if parental_bond_second_hit and _parental_bond_applies(move, attacker_ability):
        power = float(power) * 0.25
    if attacker_side.get("analytic"):
        power = float(power) * 1.3

    switch_out_power = _switch_out_power_multiplier(move, defender_side)
    if switch_out_power != 1.0:
        power = float(power) * switch_out_power

    critical_hit = _critical_hit_is_active(move, critical_hit, defender_ability)
    if defender_side.get("lucky_chant"):
        critical_hit = False
    protection_multiplier = _protection_damage_multiplier(
        move,
        attacker_ability,
        defender_side,
        category,
    )
    if protection_multiplier == 0:
        return tuple(0 for _ in RANDOM_ROLLS)

    attack_key, defense_key = _damage_stat_keys(move, category)
    attack_stage_key = attack_key
    defense_stage_key = defense_key
    attack_key = _power_trick_stat_key(
        attack_key,
        bool(attacker_side.get("power_trick")),
    )
    if room == "wonder-room":
        if defense_key == "def":
            defense_key = "spd"
        elif defense_key == "spd":
            defense_key = "def"
    defense_key = _power_trick_stat_key(
        defense_key,
        bool(defender_side.get("power_trick")),
    )
    uses_physical_defense = defense_key == "def"
    effective_defender_stat_stages = defender_stat_stages
    if defender_side.get("charge"):
        effective_defender_stat_stages = _stage_bonus(
            defender_stat_stages,
            "spd",
            1,
        )
    defender_stockpile = max(
        0,
        min(3, _side_int(defender_side, "stockpile_count", "stockpile")),
    )
    if defender_stockpile:
        effective_defender_stat_stages = _stage_bonus(
            effective_defender_stat_stages,
            "def",
            defender_stockpile,
        )
        effective_defender_stat_stages = _stage_bonus(
            effective_defender_stat_stages,
            "spd",
            defender_stockpile,
        )
    attacker_stockpile = max(
        0,
        min(3, _side_int(attacker_side, "stockpile_count", "stockpile")),
    )
    effective_attacker_stat_stages = attacker_stat_stages
    if attacker_stockpile:
        effective_attacker_stat_stages = _stage_bonus(
            effective_attacker_stat_stages,
            "def",
            attacker_stockpile,
        )
        effective_attacker_stat_stages = _stage_bonus(
            effective_attacker_stat_stages,
            "spd",
            attacker_stockpile,
        )
    effective_attacker_stat_stages = (
        None if defender_ability == "unaware" else effective_attacker_stat_stages
    )
    effective_defender_stat_stages_for_damage = (
        None if attacker_ability == "unaware" else effective_defender_stat_stages
    )
    attack = _battle_stat(
        attacker_stats,
        attack_key,
        effective_attacker_stat_stages,
        stage_key=attack_stage_key,
        ignore_negative_stage=critical_hit,
    )
    defense = _battle_stat(
        defender_stats,
        defense_key,
        effective_defender_stat_stages_for_damage,
        stage_key=defense_stage_key,
        ignore_positive_stage=critical_hit,
    )
    if move_name == "foulplay":
        foul_play_attack_key = _power_trick_stat_key(
            "atk",
            bool(defender_side.get("power_trick")),
        )
        attack = _battle_stat(
            defender_stats,
            foul_play_attack_key,
            effective_defender_stat_stages,
            stage_key=foul_play_attack_key,
            ignore_negative_stage=critical_hit,
        )
    if move_name in TARGET_STAT_STAGE_IGNORING_MOVES:
        # Sacred Sword and Darkest Lariat ignore both positive and negative
        # target stat-stage changes. Item/ability-based defensive modifiers
        # remain active below.
        defense = _battle_stat(
            defender_stats,
            defense_key,
            None,
            minimum=1,
        )
    if (
        attacker_ability == "grass-pelt"
        and terrain == "grassy"
        and move_name == "bodypress"
    ):
        attack = math.floor(attack * 1.5)
    field_commander_stacks = max(
        0,
        min(5, _side_int(attacker_side, "field_commander", "supreme_overlord")),
    )
    field_commander_boost = 1.0 + (0.1 * field_commander_stacks)
    if field_commander_stacks:
        attack = math.floor(attack * field_commander_boost)
    is_spread_move = bool(move.get("is_spread_move"))
    power_multipliers: list[tuple[str, float]] = []
    stack_multiplier = _dynamic_stack_multiplier(
        move,
        power,
        dynamic_attacker_side,
        attacker_stat_stages,
    )
    if stack_multiplier is not None:
        power_multipliers.append(("stacks", stack_multiplier))
    if parental_bond_second_hit and _parental_bond_applies(move, attacker_ability):
        power_multipliers.append(("parental_bond", 0.25))
    if attacker_side.get("analytic"):
        power_multipliers.append(("analytic", 1.3))

    if move_name == "steelroller" and terrain is None:
        return tuple(0 for _ in RANDOM_ROLLS)

    if move_name == "weatherball" and weather_for_attacker in WEATHER_BALL_TYPES:
        power = float(power) * 2
        power_multipliers.append(("weather_ball", 2.0))
    elif move_name == "terrainpulse" and terrain in TERRAIN_PULSE_TYPES and attacker_grounded:
        power = float(power) * 2
        power_multipliers.append(("terrain_pulse", 2.0))

    # Charge doubles the power of the user's next Electric-type attack.
    if attacker_side.get("charge") and move_type == "electric":
        power = float(power) * 2
        power_multipliers.append(("charge", 2.0))

    if move_name in {"solarbeam", "solarblade"} and weather_for_attacker in {"rain", "sand", "snow"}:
        power = float(power) * 0.5
        power_multipliers.append(("weather_power", 0.5))
    elif move_name == "expandingforce" and terrain == "psychic" and attacker_grounded:
        power = float(power) * 1.5
        power_multipliers.append(("terrain_power", 1.5))
        is_spread_move = True
    elif move_name == "mistyexplosion" and terrain == "misty" and attacker_grounded:
        power = float(power) * 1.5
        power_multipliers.append(("terrain_power", 1.5))
    elif move_name == "gravapple" and gravity:
        power = float(power) * 1.5
        power_multipliers.append(("gravity_power", 1.5))
    elif move_name == "risingvoltage" and terrain == "electric" and defender_grounded:
        power = float(power) * 2
        power_multipliers.append(("terrain_power", 2.0))
    elif move_name == "psyblade" and terrain == "electric":
        power = float(power) * 1.5
        power_multipliers.append(("terrain_power", 1.5))

    if (
        attacker_grounded
        and terrain in TERRAIN_MOVE_TYPES
        and move_type == TERRAIN_MOVE_TYPES[terrain]
    ):
        power = float(power) * 1.3
        power_multipliers.append(("terrain_stab", 1.3))
    if terrain == "misty" and defender_grounded and move_type == "dragon":
        power = float(power) * 0.5
        power_multipliers.append(("misty_terrain", 0.5))
    if (
        terrain == "grassy"
        and defender_grounded
        and move_name in GRASSY_TERRAIN_WEAKENED_MOVES
    ):
        power = float(power) * 0.5
        power_multipliers.append(("grassy_terrain", 0.5))

    weather_for_damage = weather_for_defender
    if (
        attacker_ability == "mega-sol"
        and not _weather_is_suppressed(attacker_ability, defender_ability)
        and not _utility_umbrella_active(effective_defender_item, magic_room)
    ):
        weather_for_damage = "sun"
    weather_damage_multiplier = 1.0
    if move_name == "hydrosteam" and weather_for_attacker == "sun":
        weather_damage_multiplier = 1.5
    elif weather_for_damage == "sun":
        if move_type == "fire":
            weather_damage_multiplier = 1.5
        elif move_type == "water":
            weather_damage_multiplier = 0.5
    elif weather_for_damage == "rain":
        if move_type == "water":
            weather_damage_multiplier = 1.5
        elif move_type == "fire":
            weather_damage_multiplier = 0.5
    stat_ability_boost = 1.0
    defender_stat_ability_boost = 1.0
    if (
        attacker_ability == "grass-pelt"
        and terrain == "grassy"
        and move_name == "bodypress"
    ):
        stat_ability_boost = 1.5
    if attacker_ability in {"huge-power", "pure-power", "hustle", "gorilla-tactics"} and category == "physical":
        stat_ability_boost = _ability_attack_multiplier(
            attacker_ability,
            category,
            move_type,
            move,
            weather=weather_for_attacker,
            attacker_current_hp=attacker_hp,
            attacker_max_hp=attacker_max_hp,
            defender_side=defender_side,
            attacker_side=attacker_side,
        )
        attack = math.floor(attack * stat_ability_boost)
    if attacker_ability == "guts" and attacker_statused and category == "physical":
        stat_ability_boost = 1.5
        attack = math.floor(attack * stat_ability_boost)
    if attacker_ability == "solar-power" and weather_for_attacker == "sun" and category == "special":
        stat_ability_boost = 1.5
        attack = math.floor(attack * stat_ability_boost)
    if effective_attacker_item == "light-ball" and str(attacker_form.get("api_name")) == "pikachu":
        attack = math.floor(attack * 2)
    if defender_ability == "marvel-scale" and defender_statused:
        defender_stat_ability_boost = 1.5
        defense = math.floor(defense * defender_stat_ability_boost)
    if effective_defender_item == "eviolite":
        defense = math.floor(defense * 1.5)
    if effective_defender_item == "assault-vest" and category == "special":
        defense = math.floor(defense * 1.5)
    if (
        weather_for_defender == "sand"
        and not uses_physical_defense
        and "rock" in {str(value).casefold() for value in defender_form.get("types", [])}
    ):
        defense = math.floor(defense * 1.5)
    if (
        weather_for_defender == "snow"
        and uses_physical_defense
        and "ice" in {str(value).casefold() for value in defender_form.get("types", [])}
    ):
        defense = math.floor(defense * 1.5)

    base = math.floor(math.floor(((2 * LEVEL / 5 + 2) * float(power) * attack) / defense) / 50) + 2
    effectiveness = type_effectiveness(
        move_type,
        list(defender_form.get("types") or []),
        attacker_ability=attacker_ability,
        defender_ability=defender_ability,
        defender_item=effective_defender_item,
        gravity=gravity,
        move_properties=_move_properties(move),
        move_name=move_name,
        defender_at_full_hp=defender_is_at_full_hp,
    )
    if effectiveness == 0:
        return tuple(0 for _ in RANDOM_ROLLS)

    selected_protean_type = str(attacker_side.get("protean_type") or "").casefold().strip()
    protean_stab = (
        attacker_ability in {"protean", "libero"}
        and (not selected_protean_type or selected_protean_type == move_type)
    )
    force_stab = bool(
        attacker_side.get("pledge_combo")
        or protean_stab
        or (
            move_name == "terablast"
            and _side_bool(attacker_side, "terastallized")
            and str(attacker_side.get("tera_type") or "").casefold() == move_type
        )
    )
    stab = 1.5 if force_stab or move_type in attacker_form.get("types", []) else 1.0
    if attacker_ability == "adaptability" and stab > 1:
        stab = 2.0
    ability_boost = _ability_attack_multiplier(
        attacker_ability,
        category,
        move_type,
        move,
        weather=weather_for_attacker,
        attacker_current_hp=attacker_hp,
        attacker_max_hp=attacker_max_hp,
        effectiveness=effectiveness,
        defender_side=defender_side,
        attacker_side=attacker_side,
    )
    # Attack stats above already include these boosts.
    if attacker_ability in {"huge-power", "pure-power", "hustle", "gorilla-tactics", "solar-power"} or (attacker_ability == "guts" and attacker_burned):
        ability_boost = 1.0
    ability_boost *= type_ability_boost
    item_boost = _structured_outgoing_item_multiplier(
        damage_item, attacker_side, category, move_type, effectiveness,
    )
    if item_boost is None:
        item_boost = _attack_item_multiplier(damage_item, category)
        if damage_item in TYPE_ITEMS and move_type in TYPE_ITEMS[damage_item]:
            item_boost *= 1.2
        if damage_item == "life-orb":
            item_boost *= 1.3
        if damage_item == "expert-belt" and effectiveness > 1:
            item_boost *= 1.2
    if attacker_ability == "technician" and float(power) <= 60:
        ability_boost *= 1.5
    if attacker_ability == "sheer-force" and effects.get("secondary_effects"):
        ability_boost *= 1.3
    if attacker_ability == "tinted-lens" and effectiveness < 1:
        ability_boost *= 2
    # Facade doubles its power while statused; the burn penalty does not also
    # halve that attack's damage. Other physical attacks retain the normal
    # burn penalty unless Guts is active.
    if (
        attacker_burned
        and category == "physical"
        and not (attacker_ability == "guts" and attacker_statused)
        and move_name != "facade"
    ):
        ability_boost *= 0.5

    defender_ability_boost = _ability_damage_multiplier(
        defender_ability,
        category,
        move_type,
        effectiveness,
        move,
        defender_at_full_hp=defender_is_at_full_hp,
        terrain=terrain,
    )
    if effective_defender_item in RESIST_BERRIES and RESIST_BERRIES[effective_defender_item] == move_type and effectiveness > 1:
        defender_ability_boost *= 0.5

    spread_boost = (
        SPREAD_DAMAGE_MULTIPLIER
        if is_spread_move and _is_doubles(battle_mode)
        else 1.0
    )
    helping_hand_boost = 1.5 if attacker_side.get("helping_hand") else 1.0
    screen_boost = _screen_damage_multiplier(
        move,
        category,
        attacker_ability,
        defender_side,
        critical_hit,
        battle_mode,
    )
    friend_guard_boost = 0.75 if defender_side.get("friend_guard") else 1.0
    critical_boost = (
        3.0 if attacker_ability == "sniper" else CRITICAL_DAMAGE_MULTIPLIER
    ) if critical_hit else 1.0
    special_move_boost = (
        4 / 3
        if move_name in {"collisioncourse", "electrodrift"} and effectiveness > 1
        else 1.0
    )
    steely_spirit_boost = (
        1.5
        if move_type == "steel"
        and (attacker_side.get("steely_spirit") or attacker_ability == "steely-spirit")
        else 1.0
    )
    aura_multiplier = 0.75 if defender_ability == "aura-break" else 4 / 3
    fairy_aura_boost = aura_multiplier if field.get("fairy_aura") and move_type == "fairy" else 1.0
    dark_aura_boost = aura_multiplier if field.get("dark_aura") and move_type == "dark" else 1.0
    rivalry_boost = _rivalry_multiplier(attacker_side)
    modifiers = (
        stab
        * effectiveness
        * ability_boost
        * item_boost
        * defender_ability_boost
        * spread_boost
        * weather_damage_multiplier
        * helping_hand_boost
        * screen_boost
        * friend_guard_boost
        * protection_multiplier
        * critical_boost
        * special_move_boost
        * steely_spirit_boost
        * fairy_aura_boost
        * dark_aura_boost
        * rivalry_boost
    )
    if _multiplier_details is not None:
        ability_detail = ability_boost
        if math.isclose(ability_detail, 1.0, rel_tol=1e-9, abs_tol=1e-9):
            ability_detail = stat_ability_boost
        details = [
            *power_multipliers,
            ("stab", stab),
            ("effectiveness", effectiveness),
            (f"ability:{attacker_ability}" if ability_detail != 1 and attacker_ability else "ability", ability_detail),
            (f"item:{damage_item}" if item_boost != 1 and damage_item else "item", item_boost),
            (f"defender_ability:{defender_ability}" if defender_ability_boost != 1 and defender_ability else "defender_ability", defender_ability_boost),
            (
                f"defender_ability:{defender_ability}"
                if defender_stat_ability_boost != 1 and defender_ability
                else "defender_ability_stat",
                defender_stat_ability_boost,
            ),
            ("spread", spread_boost),
            (f"weather:{weather_for_defender or weather_for_attacker}" if weather_damage_multiplier != 1 else "weather", weather_damage_multiplier),
            ("helping_hand", helping_hand_boost),
            ("screen", screen_boost),
            ("friend_guard", friend_guard_boost),
            ("protect", protection_multiplier),
            ("critical", critical_boost),
            ("special_move", special_move_boost),
            ("steely_spirit", steely_spirit_boost),
            ("fairy_aura", fairy_aura_boost),
            ("dark_aura", dark_aura_boost),
            ("rivalry", rivalry_boost),
            ("field_commander", field_commander_boost),
        ]
        _multiplier_details.extend(
            (str(key), float(value))
            for key, value in details
            if not math.isclose(float(value), 1.0, rel_tol=1e-9, abs_tol=1e-9)
        )
    return tuple(
        max(1, math.floor(base * (random_roll / 100) * modifiers))
        for random_roll in RANDOM_ROLLS
    )


def calculate_damage_multipliers(
    move: Mapping[str, Any],
    attacker_form: Mapping[str, Any],
    defender_form: Mapping[str, Any],
    attacker_stats: Mapping[str, int],
    defender_stats: Mapping[str, int],
    *,
    attacker_ability: str | None = None,
    defender_ability: str | None = None,
    attacker_item: str | None = None,
    defender_item: str | None = None,
    attacker_stat_stages: Mapping[str, int] | None = None,
    defender_stat_stages: Mapping[str, int] | None = None,
    attacker_burned: bool = False,
    defender_at_full_hp: bool = True,
    attacker_current_hp: int | None = None,
    defender_current_hp: int | None = None,
    battle_mode: str = "doubles",
    field_modifiers: Mapping[str, Any] | None = None,
    critical_hit: bool = False,
    critical_hit_count: int | None = None,
    selected_hit_count: int | None = None,
) -> tuple[tuple[str, float], ...]:
    """Return the non-neutral factors used for the displayed damage range.

    The trace is collected by the same one-hit formula as the actual damage
    rolls. For a multi-hit attack, the first hit is used as the representative
    factor list; the hit and Crit counters still affect whether that hit is a
    critical hit.
    """
    details: list[tuple[str, float]] = []
    move_name = str(move.get("api_name") or "").casefold()
    is_multi_hit = bool(_move_effects(move).get("multi_hit") or move_name == "beatup")
    first_hit_is_critical = bool(
        critical_hit
        or (critical_hit_count is not None and int(critical_hit_count) > 0)
    )
    calculate_damage_rolls(
        move,
        attacker_form,
        defender_form,
        attacker_stats,
        defender_stats,
        attacker_ability=attacker_ability,
        defender_ability=defender_ability,
        attacker_item=attacker_item,
        defender_item=defender_item,
        attacker_stat_stages=attacker_stat_stages,
        defender_stat_stages=defender_stat_stages,
        attacker_burned=attacker_burned,
        defender_at_full_hp=defender_at_full_hp,
        attacker_current_hp=attacker_current_hp,
        defender_current_hp=defender_current_hp,
        battle_mode=battle_mode,
        field_modifiers=field_modifiers,
        critical_hit=first_hit_is_critical,
        move_hit_index=0,
        _allow_multi_hit=is_multi_hit,
        _multiplier_details=details,
    )
    if _parental_bond_applies(move, _calculation_ability(attacker_ability)):
        details.append(("parental_bond", 1.25))
    return tuple(details)


def _damage_roll_variants(
    move: Mapping[str, Any],
    attacker_form: Mapping[str, Any],
    defender_form: Mapping[str, Any],
    attacker_stats: Mapping[str, int],
    defender_stats: Mapping[str, int],
    *,
    attacker_ability: str | None = None,
    defender_ability: str | None = None,
    attacker_item: str | None = None,
    defender_item: str | None = None,
    attacker_stat_stages: Mapping[str, int] | None = None,
    defender_stat_stages: Mapping[str, int] | None = None,
    attacker_burned: bool = False,
    defender_at_full_hp: bool = True,
    attacker_current_hp: int | None = None,
    defender_current_hp: int | None = None,
    battle_mode: str = "doubles",
    field_modifiers: Mapping[str, Any] | None = None,
    critical_hit: bool = False,
    move_hit_index: int = 0,
    parental_bond_second_hit: bool = False,
    allow_multi_hit: bool = False,
) -> tuple[tuple[tuple[int, ...], float], ...] | None:
    """Return roll sets for dynamic-power branches and their probabilities."""
    effects = _move_effects(move)
    move_name = str(move.get("api_name") or "").casefold()
    field = field_modifiers if isinstance(field_modifiers, Mapping) else {}
    attacker_side = _field_side(field, "attacker_side")
    defender_side = _field_side(field, "defender_side")
    dynamic_attacker_side = dict(attacker_side)
    dynamic_attacker_side.setdefault("ability", attacker_ability)
    magic_room = _field_id(field.get("room")) == "magic-room"
    effective_attacker_item = None if magic_room else attacker_item
    effective_defender_item = None if magic_room else defender_item
    is_dynamic = bool(effects.get("dynamic_power")) or move_name == "beatup"
    if not is_dynamic:
        shell_category = None
        if move_name == "shellsidearm":
            shell_category = _shell_sidearm_category(
                attacker_stats,
                defender_stats,
                attacker_stat_stages,
                defender_stat_stages,
            )
            categories = ("physical", "special") if shell_category is None else (shell_category,)
        else:
            categories = (None,)
        result: list[tuple[tuple[int, ...], float]] = []
        for category in categories:
            rolls = calculate_damage_rolls(
                move,
                attacker_form,
                defender_form,
                attacker_stats,
                defender_stats,
                attacker_ability=attacker_ability,
                defender_ability=defender_ability,
                attacker_item=effective_attacker_item,
                defender_item=effective_defender_item,
                attacker_stat_stages=attacker_stat_stages,
                defender_stat_stages=defender_stat_stages,
                attacker_burned=attacker_burned,
                defender_at_full_hp=defender_at_full_hp,
                attacker_current_hp=attacker_current_hp,
                defender_current_hp=defender_current_hp,
                battle_mode=battle_mode,
                field_modifiers=field_modifiers,
                critical_hit=critical_hit,
                move_hit_index=move_hit_index,
                category_override=category,
                parental_bond_second_hit=parental_bond_second_hit,
                _allow_multi_hit=allow_multi_hit,
            )
            if rolls is None:
                return None
            result.append((rolls, 1.0 / len(categories)))
        return tuple(result)

    power_variants = _dynamic_power_variants(
        move,
        attacker_form,
        defender_form,
        attacker_stats,
        defender_stats,
        attacker_stat_stages,
        defender_stat_stages,
        attacker_tailwind=bool(attacker_side.get("tailwind")),
        defender_tailwind=bool(defender_side.get("tailwind")),
        attacker_current_hp=attacker_current_hp,
        defender_current_hp=defender_current_hp,
        attacker_side=dynamic_attacker_side,
        defender_side=defender_side,
        attacker_item=effective_attacker_item,
        defender_item=effective_defender_item,
        attacker_burned=attacker_burned,
        move_hit_index=move_hit_index,
    )
    if not power_variants:
        return None
    result: list[tuple[tuple[int, ...], float]] = []
    for power, probability in power_variants:
        rolls = calculate_damage_rolls(
            move,
            attacker_form,
            defender_form,
            attacker_stats,
            defender_stats,
            attacker_ability=attacker_ability,
            defender_ability=defender_ability,
            attacker_item=effective_attacker_item,
            defender_item=effective_defender_item,
            attacker_stat_stages=attacker_stat_stages,
            defender_stat_stages=defender_stat_stages,
            attacker_burned=attacker_burned,
            defender_at_full_hp=defender_at_full_hp,
            attacker_current_hp=attacker_current_hp,
            defender_current_hp=defender_current_hp,
            battle_mode=battle_mode,
            field_modifiers=field_modifiers,
            critical_hit=critical_hit,
            move_hit_index=move_hit_index,
            power_override=power,
            parental_bond_second_hit=parental_bond_second_hit,
            _allow_multi_hit=allow_multi_hit,
        )
        if rolls is None:
            return None
        result.append((rolls, float(probability)))
    return tuple(result)


def _multi_hit_distribution(
    move: Mapping[str, Any],
    attacker_ability: str | None,
    attacker_item: str | None,
    *,
    attacker_form: Mapping[str, Any] | None = None,
    attacker_side: Mapping[str, Any] | None = None,
) -> tuple[tuple[int, float], ...] | None:
    """Return hit-count probabilities for a multi-hit move.

    The imported move metadata uses either a fixed integer or ``[2, 5]`` for
    the normal variable multi-hit group.  Skill Link and Loaded Dice are
    resolved here because they change the hit-count distribution, not the
    damage of an individual hit.
    """
    move_name = str(move.get("api_name") or "").casefold()
    if _parental_bond_applies(move, _calculation_ability(attacker_ability)):
        return ((2, 1.0),)
    if move_name == "beatup":
        count = max(
            1,
            min(6, _side_int(attacker_side or {}, "beat_up_count", default=4)),
        )
        return ((count, 1.0),)

    value = _move_effects(move).get("multi_hit")
    if value is None:
        return None
    if isinstance(value, int) and not isinstance(value, bool):
        return ((max(1, value), 1.0),)
    if isinstance(value, (list, tuple)) and len(value) == 2:
        try:
            lower, upper = int(value[0]), int(value[1])
        except (TypeError, ValueError):
            return None
        if lower <= 0 or upper < lower:
            return None
        ability = str(attacker_ability or "").casefold()
        item = str(attacker_item or "").casefold()
        form_name = str((attacker_form or {}).get("api_name") or "").casefold()
        if (
            move_name == "watershuriken"
            and (ability == "battle-bond" or form_name in {"greninja-ash", "greninja-battle-bond"})
        ):
            return ((3, 1.0),)
        if ability == "skill-link":
            return ((upper, 1.0),)
        if item == "loaded-dice" and lower == 2 and upper == 5:
            return ((4, 0.5), (5, 0.5))
        if lower == 2 and upper == 5:
            return ((2, 0.35), (3, 0.35), (4, 0.15), (5, 0.15))
        probability = 1.0 / (upper - lower + 1)
        return tuple((hits, probability) for hits in range(lower, upper + 1))
    return None


def multi_hit_count_range(
    move: Mapping[str, Any],
    attacker_ability: str | None = None,
    attacker_item: str | None = None,
    *,
    attacker_form: Mapping[str, Any] | None = None,
    attacker_side: Mapping[str, Any] | None = None,
) -> tuple[int, int] | None:
    """Return the editable hit-counter range for a multi-hit move.

    This is the public UI-facing counterpart to ``_multi_hit_distribution``.
    Skill Link and Loaded Dice determine the maximum shown, while the lower
    bound is deliberately one so a partial/missed sequence can be inspected.
    The normal in-game distribution remains unchanged when no explicit count
    is supplied.
    """
    if str(move.get("api_name") or "").casefold() == "beatup":
        return 1, 6
    if _parental_bond_applies(move, _calculation_ability(attacker_ability)):
        # Family Bond's second hit is automatic and is not an editable
        # multi-hit counter in the UI.
        return None
    distribution = _multi_hit_distribution(
        move,
        attacker_ability,
        attacker_item,
        attacker_form=attacker_form,
        attacker_side=attacker_side,
    )
    if distribution is None:
        return None
    counts = [int(count) for count, _probability in distribution]
    if not counts:
        return None
    # The normal game distribution is kept above for calculations without an
    # explicit counter.  The UI counter represents the number of successful
    # hits being inspected, so it must also allow partial sequences: a move
    # that normally starts at two hits can still be evaluated at one hit.
    return 1, max(counts)


_DYNAMIC_POWER_COUNTERS = {
    "lastrespects": ("fainted_allies", 0, 100),
    "ragefist": ("rage_fist_hits", 0, 6),
    "furycutter": ("fury_cutter_count", 1, 4),
    "beatup": ("beat_up_count", 1, 6),
}


def dynamic_power_counter_range(
    move: Mapping[str, Any],
) -> tuple[str, int, int] | None:
    """Return the editable battle-history counter for a dynamic-power move."""
    move_name = str(move.get("api_name") or "").casefold()
    counter = _DYNAMIC_POWER_COUNTERS.get(move_name)
    if counter is None:
        return None
    key, minimum, maximum = counter
    return str(key), int(minimum), int(maximum)


def calculate_dynamic_power_range(
    move: Mapping[str, Any],
    attacker_form: Mapping[str, Any],
    defender_form: Mapping[str, Any],
    attacker_stats: Mapping[str, int],
    defender_stats: Mapping[str, int],
    *,
    attacker_ability: str | None = None,
    defender_ability: str | None = None,
    attacker_item: str | None = None,
    defender_item: str | None = None,
    attacker_stat_stages: Mapping[str, int] | None = None,
    defender_stat_stages: Mapping[str, int] | None = None,
    attacker_burned: bool = False,
    attacker_current_hp: int | None = None,
    defender_current_hp: int | None = None,
    field_modifiers: Mapping[str, Any] | None = None,
    selected_hit_count: int | None = None,
) -> tuple[int, int] | None:
    """Return the resolved base-power range for a dynamic-power move.

    The range is intentionally the move power before field multipliers such as
    weather, terrain, or Charge. Those factors remain separate in the
    multiplier trace shown below the damage range.
    """
    move_name = str(move.get("api_name") or "").casefold()
    if not (_move_effects(move).get("dynamic_power") or move_name == "beatup"):
        return None
    field = field_modifiers if isinstance(field_modifiers, Mapping) else {}
    attacker_side = dict(_field_side(field, "attacker_side"))
    defender_side = _field_side(field, "defender_side")
    attacker_side.setdefault("ability", _calculation_ability(attacker_ability))
    room = _field_id(field.get("room"))
    effective_attacker_item = None if room == "magic-room" else attacker_item
    effective_defender_item = None if room == "magic-room" else defender_item
    hit_distribution = _selected_multi_hit_distribution(
        move,
        attacker_ability,
        attacker_item,
        selected_hit_count,
        attacker_form=attacker_form,
        attacker_side=attacker_side,
    )
    hit_count = 1
    if hit_distribution:
        hit_count = max(1, max(int(count) for count, _probability in hit_distribution))
    powers: list[int] = []
    for hit_index in range(hit_count):
        power = _dynamic_move_power(
            move,
            attacker_form,
            defender_form,
            attacker_stats,
            defender_stats,
            attacker_stat_stages,
            defender_stat_stages,
            attacker_current_hp=attacker_current_hp,
            defender_current_hp=defender_current_hp,
            attacker_side=attacker_side,
            defender_side=defender_side,
            attacker_item=effective_attacker_item,
            defender_item=effective_defender_item,
            attacker_burned=attacker_burned,
            move_hit_index=hit_index,
        )
        if isinstance(power, (int, float)) and not isinstance(power, bool) and power > 0:
            powers.append(int(power))
    if not powers:
        return None
    return min(powers), max(powers)


def _selected_multi_hit_distribution(
    move: Mapping[str, Any],
    attacker_ability: str | None,
    attacker_item: str | None,
    selected_hit_count: int | None,
    *,
    attacker_form: Mapping[str, Any] | None = None,
    attacker_side: Mapping[str, Any] | None = None,
) -> tuple[tuple[int, float], ...] | None:
    """Resolve the normal hit distribution or one UI-selected hit count."""
    distribution = _multi_hit_distribution(
        move,
        attacker_ability,
        attacker_item,
        attacker_form=attacker_form,
        attacker_side=attacker_side,
    )
    if distribution is None or selected_hit_count is None:
        return distribution
    try:
        selected = int(selected_hit_count)
    except (TypeError, ValueError):
        return ()
    move_name = str(move.get("api_name") or "").casefold()
    allowed_counts = set(range(1, 7)) if move_name == "beatup" else {
        int(count) for count, _probability in distribution
    }
    maximum = max(allowed_counts, default=0)
    # The UI counter is an analysis control, not a claim that the move's
    # normal distribution can never stop earlier.  In particular, Champions
    # users need to inspect the first hit of a normally 2–5-hit move.
    if not 1 <= selected <= maximum:
        return ()
    return ((selected, 1.0),)


def _outcomes_from_rolls(rolls: tuple[int, ...]) -> tuple[tuple[int, float], ...]:
    """Collapse the 16 equally likely rolls into ``(damage, probability)``."""
    counts: dict[int, int] = {}
    for roll in rolls:
        counts[int(roll)] = counts.get(int(roll), 0) + 1
    denominator = float(len(rolls))
    return tuple(
        (damage, count / denominator)
        for damage, count in sorted(counts.items())
    )


def calculate_damage_outcomes(
    move: Mapping[str, Any],
    attacker_form: Mapping[str, Any],
    defender_form: Mapping[str, Any],
    attacker_stats: Mapping[str, int],
    defender_stats: Mapping[str, int],
    *,
    attacker_ability: str | None = None,
    defender_ability: str | None = None,
    attacker_item: str | None = None,
    defender_item: str | None = None,
    attacker_stat_stages: Mapping[str, int] | None = None,
    defender_stat_stages: Mapping[str, int] | None = None,
    attacker_burned: bool = False,
    defender_at_full_hp: bool = True,
    attacker_current_hp: int | None = None,
    defender_current_hp: int | None = None,
    battle_mode: str = "doubles",
    field_modifiers: Mapping[str, Any] | None = None,
    critical_hit: bool = False,
    critical_hit_count: int | None = None,
    selected_hit_count: int | None = None,
    _return_recovery_details: bool = False,
) -> tuple[tuple[int, float], ...] | tuple[tuple[int, int, str | None, float], ...] | None:
    """Return the possible damage of one complete attack.

    A normal attack produces the usual 16-roll distribution.  For a
    multi-hit move this convolves the individual hits and the imported
    2–5-hit probabilities.  When ``selected_hit_count`` is supplied, that
    exact counter value replaces the normal distribution.  ``critical_hit_count``
    applies Crits to the first N individual hits, so multi-hit Crits are not
    incorrectly treated as an all-or-nothing attack.  The target's current HP
    and one-use berries are updated between hits so an individual attack can
    stop when it KOs.  The private recovery-details flag is used by
    ``calculate_damage_result`` to expose raw damage separately from HP
    restored by a consumed item.
    """
    field = field_modifiers if isinstance(field_modifiers, Mapping) else {}
    move_name = str(move.get("api_name") or "").casefold()
    attacker_side = _field_side(field, "attacker_side")
    multi_hit = _selected_multi_hit_distribution(
        move,
        attacker_ability,
        attacker_item,
        selected_hit_count,
        attacker_form=attacker_form,
        attacker_side=attacker_side,
    )
    if multi_hit is None:
        variants = _damage_roll_variants(
            move,
            attacker_form,
            defender_form,
            attacker_stats,
            defender_stats,
            attacker_ability=attacker_ability,
            defender_ability=defender_ability,
            attacker_item=attacker_item,
            defender_item=defender_item,
            attacker_stat_stages=attacker_stat_stages,
            defender_stat_stages=defender_stat_stages,
            attacker_burned=attacker_burned,
            defender_at_full_hp=defender_at_full_hp,
            attacker_current_hp=attacker_current_hp,
            defender_current_hp=defender_current_hp,
            battle_mode=battle_mode,
            field_modifiers=field_modifiers,
            critical_hit=critical_hit,
            allow_multi_hit=False,
        )
        if variants is None:
            return None
        defender_max_hp = _max_hp(defender_stats)
        starting_hp = _current_hp(defender_current_hp, defender_max_hp)
        room = _field_id(field.get("room"))
        initial_item = None if room == "magic-room" else defender_item
        thrown_item = (
            attacker_item
            if move_name == "fling" and room != "magic-room"
            else None
        )
        effectiveness = calculate_effectiveness(
            move,
            attacker_form,
            defender_form,
            attacker_ability=attacker_ability,
            defender_ability=defender_ability,
            attacker_item=attacker_item,
            defender_item=defender_item,
            field_modifiers=field_modifiers,
            defender_at_full_hp=defender_at_full_hp,
        )
        dynamic_damage = bool(_move_effects(move).get("dynamic_damage"))
        detailed_distribution: dict[tuple[int, int, str | None], float] = {}
        for rolls, variant_probability in variants:
            if not rolls:
                return None
            for damage, roll_probability in _outcomes_from_rolls(rolls):
                damage = int(damage)
                recovered = 0
                recovery_item: str | None = None
                remaining_hp = starting_hp - damage
                if remaining_hp > 0:
                    healed_hp, remaining_item = _post_hit_berry_effects(
                        remaining_hp,
                        defender_max_hp,
                        initial_item,
                        effectiveness,
                        damage,
                        not dynamic_damage,
                    )
                    recovered = max(0, healed_hp - remaining_hp)
                    if recovered > 0:
                        recovery_item = initial_item
                    if recovered == 0 and thrown_item:
                        fling_hp, fling_recovered = _post_fling_item_effects(
                            healed_hp,
                            defender_max_hp,
                            thrown_item,
                            effectiveness,
                            damage,
                        )
                        if fling_recovered > 0:
                            healed_hp = fling_hp
                            recovered = fling_recovered
                            recovery_item = thrown_item
                key = (damage, recovered, recovery_item)
                detailed_distribution[key] = detailed_distribution.get(key, 0.0) + (
                    float(variant_probability) * roll_probability
                )
        if _return_recovery_details:
            return tuple(
                (*key, probability)
                for key, probability in sorted(detailed_distribution.items())
                if probability > 0
            )
        distribution: dict[int, float] = {}
        for (damage, _recovered, _recovery_item), probability in detailed_distribution.items():
            distribution[damage] = distribution.get(damage, 0.0) + probability
        return tuple(
            (damage, probability)
            for damage, probability in sorted(distribution.items())
            if probability > 0
        )

    if not multi_hit:
        return None

    if critical_hit_count is not None:
        try:
            critical_hit_count = max(0, int(critical_hit_count))
        except (TypeError, ValueError):
            return None

    attacker_max_hp = _max_hp(attacker_stats)
    defender_max_hp = _max_hp(defender_stats)
    attacker_hp = _current_hp(attacker_current_hp, attacker_max_hp)
    starting_hp = _current_hp(defender_current_hp, defender_max_hp)
    if starting_hp <= 0:
        if _return_recovery_details:
            return ((0, 0, None, 1.0),)
        return ((0, 1.0),)

    room = _field_id(field.get("room"))
    initial_item = None if room == "magic-room" else defender_item
    effectiveness = calculate_effectiveness(
        move,
        attacker_form,
        defender_form,
        attacker_ability=attacker_ability,
        defender_ability=defender_ability,
        attacker_item=attacker_item,
        defender_item=defender_item,
        field_modifiers=field_modifiers,
    )
    dynamic_damage = bool(_move_effects(move).get("dynamic_damage"))
    move_name = str(move.get("api_name") or "").casefold()
    detailed_distribution: dict[tuple[int, int, str | None], float] = {}

    for hit_count, hit_count_probability in multi_hit:
        # State: current target HP, current item, accumulated damage, and a
        # terminal flag.  Damage ranges intentionally keep adding the
        # selected number of hits after the target would have fainted.  This
        # gives the UI a useful theoretical 9/10-hit range for a move that
        # already KOs on hit 8.  The separate KO simulation still stops at
        # the first KO and remains the source of KO chances.
        states: dict[tuple[int, str | None, int, int, str | None, bool], float] = {
            (starting_hp, initial_item, 0, 0, None, False): float(hit_count_probability)
        }
        for hit_index in range(hit_count):
            next_states: dict[tuple[int, str | None, int, int, str | None, bool], float] = {}
            for (
                current_hp,
                current_item,
                total_damage,
                total_recovered,
                recovery_item,
                terminal,
            ), state_probability in states.items():
                if _move_effects(move).get("always_critical"):
                    hit_is_critical = True
                elif critical_hit_count is not None:
                    hit_is_critical = hit_index < critical_hit_count
                else:
                    hit_is_critical = bool(critical_hit)
                # After a previous hit has KO'd the target, subsequent hits
                # are evaluated against a one-HP, non-full target without a
                # held item.  These hits are only for the displayed
                # theoretical total; no recovery or berry can occur after a
                # KO.
                calculation_hp = 1 if terminal else current_hp
                calculation_item = None if terminal else current_item
                variants = _damage_roll_variants(
                    move,
                    attacker_form,
                    defender_form,
                    attacker_stats,
                    defender_stats,
                    attacker_ability=attacker_ability,
                    defender_ability=defender_ability,
                    attacker_item=attacker_item,
                    defender_item=calculation_item,
                    attacker_stat_stages=attacker_stat_stages,
                    defender_stat_stages=defender_stat_stages,
                    attacker_burned=attacker_burned,
                    defender_at_full_hp=bool(
                        not terminal
                        and defender_at_full_hp
                        and current_hp >= defender_max_hp
                    ),
                    attacker_current_hp=attacker_hp,
                    defender_current_hp=calculation_hp,
                    battle_mode=battle_mode,
                    field_modifiers=field_modifiers,
                    critical_hit=hit_is_critical,
                    move_hit_index=hit_index,
                    parental_bond_second_hit=(
                        hit_index == 1
                        and _parental_bond_applies(
                            move,
                            _calculation_ability(attacker_ability),
                        )
                    ),
                    allow_multi_hit=True,
                )
                if variants is None:
                    return None
                for rolls, variant_probability in variants:
                    if not rolls:
                        return None
                    roll_probability = (
                        state_probability * float(variant_probability) / len(rolls)
                    )
                    for damage in rolls:
                        damage = int(damage)
                        new_hp = calculation_hp - damage
                        new_total = total_damage + damage
                        if terminal or new_hp <= 0:
                            key = (0, None, new_total, total_recovered, recovery_item, True)
                            next_states[key] = next_states.get(key, 0.0) + roll_probability
                            continue
                        previous_hp = new_hp
                        new_hp, new_item = _post_hit_berry_effects(
                            new_hp,
                            defender_max_hp,
                            current_item,
                            effectiveness,
                            damage,
                            not dynamic_damage,
                        )
                        recovered = max(0, new_hp - previous_hp)
                        new_total_recovered = total_recovered + recovered
                        new_recovery_item = recovery_item
                        if recovered > 0:
                            new_recovery_item = current_item
                        if (
                            move_name == "knockoff"
                            and damage > 0
                            and _item_can_be_removed(current_item, defender_form)
                        ):
                            new_item = None
                        key = (
                            new_hp,
                            new_item,
                            new_total,
                            new_total_recovered,
                            new_recovery_item,
                            False,
                        )
                        next_states[key] = next_states.get(key, 0.0) + roll_probability
            states = next_states

        for (
            _current_hp_value,
            _current_item,
            total_damage,
            total_recovered,
            recovery_item,
            _terminal,
        ), probability in states.items():
            key = (total_damage, total_recovered, recovery_item)
            detailed_distribution[key] = detailed_distribution.get(key, 0.0) + probability

    if _return_recovery_details:
        return tuple(
            (*key, probability)
            for key, probability in sorted(detailed_distribution.items())
            if probability > 0
        )
    distribution: dict[int, float] = {}
    for (damage, _recovered, _recovery_item), probability in detailed_distribution.items():
        distribution[damage] = distribution.get(damage, 0.0) + probability
    return tuple(
        (damage, probability)
        for damage, probability in sorted(distribution.items())
        if probability > 0
    )


def _hit_count_bounds(
    move: Mapping[str, Any],
    attacker_ability: str | None,
    attacker_item: str | None,
    selected_hit_count: int | None,
    *,
    attacker_form: Mapping[str, Any] | None = None,
    attacker_side: Mapping[str, Any] | None = None,
) -> tuple[int, int]:
    """Return the hit-count bounds needed for per-hit self damage."""
    if selected_hit_count is not None:
        try:
            selected = max(1, int(selected_hit_count))
        except (TypeError, ValueError):
            selected = 1
        return selected, selected
    distribution = _multi_hit_distribution(
        move,
        attacker_ability,
        attacker_item,
        attacker_form=attacker_form,
        attacker_side=attacker_side,
    )
    if not distribution:
        return 1, 1
    counts = [int(count) for count, _probability in distribution]
    return min(counts), max(counts)


def calculate_self_damage_details(
    move: Mapping[str, Any],
    attacker_form: Mapping[str, Any],
    defender_form: Mapping[str, Any],
    attacker_stats: Mapping[str, int],
    defender_stats: Mapping[str, int] | None = None,
    *,
    attacker_ability: str | None = None,
    defender_ability: str | None = None,
    attacker_item: str | None = None,
    defender_item: str | None = None,
    field_modifiers: Mapping[str, Any] | None = None,
    attacker_stat_stages: Mapping[str, int] | None = None,
    defender_stat_stages: Mapping[str, int] | None = None,
    selected_hit_count: int | None = None,
    damage_outcomes: tuple[tuple[int, float], ...] | None = None,
) -> dict[str, Any] | None:
    """Return self-damage components caused by one successful move use.

    The target-damage distribution is passed in from the UI so recoil follows
    the exact same rolls, item effects, Crits, multi-hit count and berries as
    the displayed attack.  The returned ``total`` is the range of HP lost by
    the attacker; ``components`` keeps the reasons separate for the detail
    text and for future KO-state simulation.
    """
    if damage_outcomes is None:
        return None
    damage_values = [max(0, int(damage)) for damage, _probability in damage_outcomes]
    if not damage_values:
        return None

    field = field_modifiers if isinstance(field_modifiers, Mapping) else {}
    attacker_side = _field_side(field, "attacker_side")
    room = _field_id(field.get("room"))
    weather = _field_id(field.get("weather"))
    effective_attacker_item = None if room == "magic-room" else attacker_item
    effective_defender_item = None if room == "magic-room" else defender_item
    attacker_ability = _calculation_ability(attacker_ability)
    defender_ability = _calculation_ability(defender_ability)
    move_name = str(move.get("api_name") or "").casefold()
    damage_item = None if move_name == "fling" else effective_attacker_item
    components: list[tuple[str, tuple[int, int]]] = []
    target_was_damaged = any(value > 0 for value in damage_values)
    move_category = str(move.get("category") or "status").casefold()
    if (
        str(move.get("api_name") or "").casefold() == "shellsidearm"
        and isinstance(defender_stats, Mapping)
    ):
        move_category = _shell_sidearm_category(
            attacker_stats,
            defender_stats,
            attacker_stat_stages,
            defender_stat_stages,
        ) or "special"

    recoil_fraction = _move_recoil_fraction(move)
    if recoil_fraction and target_was_damaged and attacker_ability not in RECOIL_BLOCKING_ABILITIES:
        numerator, denominator = recoil_fraction
        recoil_values = [
            _round_half_up_fraction(value, numerator, denominator)
            for value in damage_values
            if value > 0
        ]
        if recoil_values:
            components.append(("move_recoil", (min(recoil_values), max(recoil_values))))

    attacker_max_hp = _max_hp(attacker_stats)
    if target_was_damaged and _life_orb_recoil_applies(
        move,
        attacker_ability,
        damage_item,
    ):
        life_orb_damage = max(1, attacker_max_hp // 10)
        components.append(("life_orb", (life_orb_damage, life_orb_damage)))

    fixed_self_damage = _self_max_hp_loss(
        move,
        attacker_ability,
        attacker_max_hp,
    )
    if fixed_self_damage:
        components.append(("self_hp_loss", (fixed_self_damage, fixed_self_damage)))

    if attacker_ability == "solar-power" and weather == "sun" and not _utility_umbrella_active(
        effective_attacker_item,
        room == "magic-room",
    ):
        solar_power_damage = max(1, attacker_max_hp // 8)
        components.append(("solar_power", (solar_power_damage, solar_power_damage)))

    properties = {str(value).casefold() for value in move.get("properties", [])}
    contact_allowed = (
        _move_is_contact(move, move_category)
        and target_was_damaged
        and attacker_ability not in CONTACT_SUPPRESSING_ABILITIES
        and effective_attacker_item not in CONTACT_SUPPRESSING_ITEMS
        and attacker_ability != "magic-guard"
    )
    if contact_allowed:
        minimum_hits, maximum_hits = _hit_count_bounds(
            move,
            attacker_ability,
            effective_attacker_item,
            selected_hit_count,
            attacker_form=attacker_form,
            attacker_side=attacker_side,
        )
        contact_components: list[tuple[str, int]] = []
        if defender_ability in CONTACT_DAMAGE_ABILITIES:
            contact_components.append((defender_ability, max(1, attacker_max_hp // 8)))
        if effective_defender_item in CONTACT_DAMAGE_ITEMS:
            contact_components.append((effective_defender_item, max(1, attacker_max_hp // 6)))
        for component_key, damage_per_hit in contact_components:
            components.append(
                (
                    component_key,
                    (damage_per_hit * minimum_hits, damage_per_hit * maximum_hits),
                )
            )

    if not components:
        return None
    minimum = sum(ranges[0] for _key, ranges in components)
    maximum = sum(ranges[1] for _key, ranges in components)
    return {
        "total": (minimum, maximum),
        "components": tuple(components),
    }


def calculate_damage_result(
    move: Mapping[str, Any],
    attacker_form: Mapping[str, Any],
    defender_form: Mapping[str, Any],
    attacker_stats: Mapping[str, int],
    defender_stats: Mapping[str, int],
    *,
    attacker_ability: str | None = None,
    defender_ability: str | None = None,
    attacker_item: str | None = None,
    defender_item: str | None = None,
    attacker_stat_stages: Mapping[str, int] | None = None,
    defender_stat_stages: Mapping[str, int] | None = None,
    attacker_burned: bool = False,
    defender_at_full_hp: bool = True,
    attacker_current_hp: int | None = None,
    defender_current_hp: int | None = None,
    battle_mode: str = "doubles",
    field_modifiers: Mapping[str, Any] | None = None,
    critical_hit: bool = False,
    critical_hit_count: int | None = None,
    selected_hit_count: int | None = None,
) -> DamageResult:
    """Calculate the shared per-attack values once for all UI consumers."""
    outcome_details = calculate_damage_outcomes(
        move,
        attacker_form,
        defender_form,
        attacker_stats,
        defender_stats,
        attacker_ability=attacker_ability,
        defender_ability=defender_ability,
        attacker_item=attacker_item,
        defender_item=defender_item,
        attacker_stat_stages=attacker_stat_stages,
        defender_stat_stages=defender_stat_stages,
        attacker_burned=attacker_burned,
        defender_at_full_hp=defender_at_full_hp,
        attacker_current_hp=attacker_current_hp,
        defender_current_hp=defender_current_hp,
        battle_mode=battle_mode,
        field_modifiers=field_modifiers,
        critical_hit=critical_hit,
        critical_hit_count=critical_hit_count,
        selected_hit_count=selected_hit_count,
        _return_recovery_details=True,
    )
    if not outcome_details:
        return DamageResult(None, None, None, None, ())

    raw_outcomes: dict[int, float] = {}
    net_damages: list[int] = []
    recovery_values: dict[str, list[int]] = {}
    for raw_damage, recovered, recovery_item, probability in outcome_details:
        raw_damage = int(raw_damage)
        recovered = max(0, int(recovered))
        raw_outcomes[raw_damage] = raw_outcomes.get(raw_damage, 0.0) + float(probability)
        net_damages.append(max(0, raw_damage - recovered))
        if recovery_item and recovered > 0:
            recovery_values.setdefault(str(recovery_item), []).append(recovered)

    outcomes = tuple(
        (damage, probability)
        for damage, probability in sorted(raw_outcomes.items())
        if probability > 0
    )
    damages = tuple(raw_outcomes)
    damage_range = (min(damages), max(damages))
    net_damage_range = (min(net_damages), max(net_damages))
    percent_range = damage_percent_range(
        net_damage_range,
        _max_hp(defender_stats),
    )
    recovery = tuple(
        (
            item_id,
            (min(amounts), max(amounts)),
        )
        for item_id, amounts in sorted(recovery_values.items())
        if amounts
    )
    self_damage = calculate_self_damage_details(
        move,
        attacker_form,
        defender_form,
        attacker_stats,
        defender_stats,
        attacker_ability=attacker_ability,
        defender_ability=defender_ability,
        attacker_item=attacker_item,
        defender_item=defender_item,
        field_modifiers=field_modifiers,
        attacker_stat_stages=attacker_stat_stages,
        defender_stat_stages=defender_stat_stages,
        selected_hit_count=selected_hit_count,
        damage_outcomes=outcomes,
    )
    multipliers = calculate_damage_multipliers(
        move,
        attacker_form,
        defender_form,
        attacker_stats,
        defender_stats,
        attacker_ability=attacker_ability,
        defender_ability=defender_ability,
        attacker_item=attacker_item,
        defender_item=defender_item,
        attacker_stat_stages=attacker_stat_stages,
        defender_stat_stages=defender_stat_stages,
        attacker_burned=attacker_burned,
        defender_at_full_hp=defender_at_full_hp,
        attacker_current_hp=attacker_current_hp,
        defender_current_hp=defender_current_hp,
        battle_mode=battle_mode,
        field_modifiers=field_modifiers,
        critical_hit=critical_hit,
        critical_hit_count=critical_hit_count,
        selected_hit_count=selected_hit_count,
    )
    dynamic_power_range = calculate_dynamic_power_range(
        move,
        attacker_form,
        defender_form,
        attacker_stats,
        defender_stats,
        attacker_ability=attacker_ability,
        defender_ability=defender_ability,
        attacker_item=attacker_item,
        defender_item=defender_item,
        attacker_stat_stages=attacker_stat_stages,
        defender_stat_stages=defender_stat_stages,
        attacker_burned=attacker_burned,
        attacker_current_hp=attacker_current_hp,
        defender_current_hp=defender_current_hp,
        field_modifiers=field_modifiers,
        selected_hit_count=selected_hit_count,
    )
    return DamageResult(
        outcomes=outcomes,
        damage_range=damage_range,
        percent_range=percent_range,
        self_damage=self_damage,
        multipliers=multipliers,
        recovery=recovery,
        dynamic_power_range=dynamic_power_range,
    )


def _healing_amount(specification: int | str, max_hp: int) -> int:
    if isinstance(specification, int):
        return max(0, specification)
    if specification == "quarter":
        return max(1, max_hp // 4)
    if specification == "eighth":
        return max(1, max_hp // 8)
    if specification == "sixteenth":
        return max(1, max_hp // 16)
    return 0


def _post_hit_berry_effects(
    hp: int,
    max_hp: int,
    item_id: str | None,
    effectiveness: float,
    damage_dealt: int,
    type_effectiveness_applies: bool,
) -> tuple[int, str | None]:
    """Apply one-use berry effects after a hit and return the new item state."""
    if hp <= 0 or not item_id or damage_dealt <= 0:
        return hp, item_id

    if (
        type_effectiveness_applies
        and item_id in RESIST_BERRIES
        and effectiveness > 1
    ):
        # The damage of this hit was already reduced by the berry.  It is
        # consumed before the next attack.
        return hp, None

    if type_effectiveness_applies and item_id == "enigma-berry" and effectiveness > 1:
        return min(max_hp, hp + max(1, max_hp // 4)), None

    recovery = RECOVERY_BERRIES.get(item_id)
    if recovery and hp <= max_hp // 2:
        return min(max_hp, hp + _healing_amount(recovery[1], max_hp)), None

    return hp, item_id


def _post_fling_item_effects(
    hp: int,
    max_hp: int,
    item_id: str | None,
    effectiveness: float,
    damage_dealt: int,
) -> tuple[int, int]:
    """Apply immediate HP recovery from an item activated by Schleuder."""
    if hp <= 0 or not item_id or damage_dealt <= 0:
        return hp, 0

    if item_id == "enigma-berry" and effectiveness > 1:
        recovery = max(1, max_hp // 4)
        return min(max_hp, hp + recovery), recovery

    recovery = RECOVERY_BERRIES.get(item_id)
    if recovery and hp <= max_hp // 2:
        healed_hp = min(max_hp, hp + _healing_amount(recovery[1], max_hp))
        return healed_hp, max(0, healed_hp - hp)
    return hp, 0


def _end_turn_hp_update(
    hp: int,
    max_hp: int,
    defender_form: Mapping[str, Any],
    defender_item: str | None,
    terrain: str | None,
    defender_grounded: bool,
    defender_side: Mapping[str, Any],
    *,
    weather: str | None = None,
    defender_ability: str | None = None,
) -> int:
    """Apply the persistent end-of-turn HP effects relevant to KO timing."""
    if hp <= 0:
        return hp

    if terrain == "grassy" and defender_grounded:
        hp = min(max_hp, hp + max(1, max_hp // 16))

    if defender_item in END_TURN_RECOVERY_ITEMS:
        defender_types = {str(value).casefold() for value in defender_form.get("types", [])}
        if defender_item == "leftovers" or "poison" in defender_types:
            hp = min(max_hp, hp + max(1, max_hp // 16))
        else:
            hp = max(0, hp - max(1, max_hp // 8))

    defender_types = {str(value).casefold() for value in defender_form.get("types", [])}
    if defender_side.get("leech_seed") and "grass" not in defender_types:
        hp = max(0, hp - max(1, max_hp // 8))
    if defender_side.get("salt_cure"):
        salt_cure_damage = max(1, max_hp // (4 if defender_types & {"water", "steel"} else 8))
        hp = max(0, hp - salt_cure_damage)
    if defender_side.get("nightmare"):
        hp = max(0, hp - max(1, max_hp // 4))
    if _status_is_burned(defender_side.get("status")):
        burn_damage = max(1, max_hp // 16)
        if defender_ability == "heatproof":
            burn_damage = max(1, burn_damage // 2)
        hp = max(0, hp - burn_damage)
    if defender_ability == "dry-skin":
        if weather == "sun":
            hp = max(0, hp - max(1, max_hp // 8))
        elif weather == "rain":
            hp = min(max_hp, hp + max(1, max_hp // 8))
    if defender_ability == "solar-power" and weather == "sun":
        hp = max(0, hp - max(1, max_hp // 8))
    return hp


def _ko_effect_keys(
    move: Mapping[str, Any],
    attacker_form: Mapping[str, Any],
    attacker_ability: str | None,
    attacker_item: str | None,
    defender_form: Mapping[str, Any],
    defender_ability: str | None,
    defender_item: str | None,
    category: str,
    effectiveness: float,
    battle_mode: str,
    field_modifiers: Mapping[str, Any] | None,
    defender_at_full_hp: bool,
    critical_hit: bool = False,
    critical_hit_count: int | None = None,
) -> tuple[str, ...]:
    """Return the active effects that the KO simulation applies."""
    field = field_modifiers if isinstance(field_modifiers, Mapping) else {}
    terrain = _field_id(field.get("terrain"))
    weather = _field_id(field.get("weather"))
    room = _field_id(field.get("room"))
    gravity = bool(field.get("gravity"))
    attacker_side = _field_side(field, "attacker_side")
    defender_side = _field_side(field, "defender_side")
    magic_room = room == "magic-room"
    effective_attacker_item = None if magic_room else attacker_item
    effective_item = None if room == "magic-room" else defender_item
    attacker_ability = _calculation_ability(attacker_ability)
    defender_ability = _effective_defender_ability(
        attacker_ability,
        _calculation_ability(defender_ability),
    )
    attacker_grounded = _is_grounded(
        attacker_form,
        attacker_ability,
        effective_attacker_item,
        gravity,
    )
    weather_for_attacker = (
        None
        if _utility_umbrella_active(effective_attacker_item, magic_room)
        or _weather_is_suppressed(attacker_ability, defender_ability)
        else weather
    )
    if attacker_ability == "mega-sol" and not _weather_is_suppressed(
        attacker_ability,
        defender_ability,
    ):
        weather_for_attacker = "sun"
    grounded = _is_grounded(
        defender_form,
        defender_ability,
        effective_item,
        gravity,
    )
    effects: list[str] = []

    move_effects = _move_effects(move)
    move_name = str(move.get("api_name") or "").casefold()
    damage_item = None if move_name == "fling" else effective_attacker_item
    if move_name == "naturepower":
        category = "special"
    critical_hit = bool(
        critical_hit
        or (critical_hit_count is not None and critical_hit_count > 0)
        or move_effects.get("always_critical")
    ) and defender_ability not in {
        "battle-armor",
        "shell-armor",
    }
    if defender_side.get("lucky_chant"):
        critical_hit = False
    has_fixed_damage = (
        move_effects.get("fixed_damage") is not None
        or move_effects.get("dynamic_damage")
    )
    move_type, _ = _resolve_move_type(
        move,
        attacker_ability,
        terrain,
        weather_for_attacker,
        attacker_grounded,
        attacker_form,
        attacker_side,
    )

    if move_name in HP_DEPENDENT_POWER_MOVES:
        effects.append("current_hp_power")
    if move_name in HP_DEPENDENT_DAMAGE_MOVES:
        effects.append("current_hp_damage")
    if move_effects.get("dynamic_power") or move_name == "beatup":
        if move_name == "fling":
            if _fling_is_available(
                effective_attacker_item,
                attacker_side,
                attacker_ability,
            ):
                effects.append(f"fling_item:{effective_attacker_item}")
                item_record = _side_item_record(
                    attacker_side,
                    effective_attacker_item,
                )
                fling_effect = str(
                    item_record.get("fling_effect") or ""
                ).casefold() if item_record else ""
                if fling_effect:
                    effects.append(f"fling_effect:{fling_effect}")
        else:
            effects.append("dynamic_power")
    if move_name in {"lowkick", "grassknot", "heavyslam", "heatcrash"}:
        effects.append("weight_power")
    if move_name in {"electroball", "gyroball"}:
        effects.append("speed_power")
    if move_effects.get("always_critical"):
        effects.append("always_critical")
    if move_name in {"counter", "mirrorcoat", "metalburst", "comeuppance"}:
        effects.append("previous_damage")
    if move_effects.get("multi_hit"):
        effects.append("multi_hit")

    if defender_at_full_hp:
        _, hazard_details = _entry_hazard_damage(
            defender_form,
            1,
            defender_ability,
            effective_item,
            gravity,
            defender_side,
        )
        if any(key == "stealth_rock" for key, _damage in hazard_details):
            effects.append("stealth_rock")
        if any(key == "spikes" for key, _damage in hazard_details):
            effects.append("spikes")

    if (
        attacker_side.get("charge")
        and move_type == "electric"
        and not has_fixed_damage
    ):
        effects.append("charge")

    attack_key, defense_key = _damage_stat_keys(move, category)
    if room == "wonder-room":
        if defense_key == "def":
            defense_key = "spd"
        elif defense_key == "spd":
            defense_key = "def"
    modifier_defense_key = _power_trick_stat_key(
        defense_key,
        bool(defender_side.get("power_trick")),
    )
    if (
        defender_side.get("charge")
        and modifier_defense_key == "spd"
        and not has_fixed_damage
    ):
        effects.append("charge_spd")
    if (
        attacker_side.get("tailwind") or defender_side.get("tailwind")
    ) and move_name in {"electroball", "gyroball"}:
        effects.append("tailwind")
    if (
        attacker_side.get("power_trick") and attack_key in {"atk", "def"}
    ) or (
        defender_side.get("power_trick") and defense_key in {"atk", "def"}
    ):
        effects.append("power_trick")
    if _switch_out_power_multiplier(move, defender_side) != 1.0:
        effects.append("switch_out")

    if attacker_side.get("helping_hand") and not has_fixed_damage:
        effects.append("helping_hand")
    if _rivalry_multiplier(attacker_side) != 1.0:
        effects.append("rivalry")
    if attacker_side.get("analytic") and not has_fixed_damage:
        effects.append("analytic")
    if _side_int(attacker_side, "field_commander", "supreme_overlord") > 0:
        effects.append("field_commander")
    if _parental_bond_applies(move, attacker_ability):
        effects.append("parental_bond")
    if defender_side.get("friend_guard"):
        effects.append("friend_guard")
    if (
        _side_int(attacker_side, "stockpile_count", "stockpile") > 0
        or _side_int(defender_side, "stockpile_count", "stockpile") > 0
    ):
        effects.append("stockpile")

    protection_multiplier = _protection_damage_multiplier(
        move,
        attacker_ability,
        defender_side,
        category,
    )
    if defender_side.get("protect"):
        if protection_multiplier == 0:
            effects.append("protect")
        elif protection_multiplier < 1:
            if attacker_ability == "unseen-fist":
                effects.append("protect_unseen_fist")
            elif attacker_ability == "piercing-drill":
                effects.append("protect_piercing_drill")
            else:
                effects.append("protect_quarter")
        else:
            effects.append("protect_bypassed")

    if not has_fixed_damage and category in {"physical", "special"}:
        screen_multiplier = _screen_damage_multiplier(
            move,
            category,
            attacker_ability,
            defender_side,
            critical_hit,
            battle_mode,
        )
        screen_is_relevant = bool(defender_side.get("aurora_veil")) or (
            category == "physical" and bool(defender_side.get("reflect"))
        ) or (
            category == "special" and bool(defender_side.get("light_screen"))
        )
        if screen_is_relevant:
            if screen_multiplier < 1:
                if defender_side.get("aurora_veil"):
                    effects.append("aurora_veil")
                elif category == "physical":
                    effects.append("reflect")
                else:
                    effects.append("light_screen")
            elif critical_hit:
                effects.append("critical_ignores_screens")
            elif attacker_ability in SCREEN_BYPASS_ABILITIES:
                effects.append("infiltrator")
            elif move_name in SCREEN_BREAKING_MOVES:
                effects.append("screens_broken")

    if terrain == "grassy" and grounded:
        effects.append("grassy_terrain")
    if effective_item == "leftovers":
        effects.append("leftovers")
    elif effective_item == "black-sludge":
        defender_types = {str(value).casefold() for value in defender_form.get("types", [])}
        effects.append("black_sludge" if "poison" in defender_types else "black_sludge_damage")
    if effective_item in RECOVERY_BERRIES:
        effects.append(str(effective_item))
    if effective_item == FOCUS_SASH_ITEM and defender_at_full_hp:
        effects.append(FOCUS_SASH_ITEM)
    if (
        protection_multiplier > 0
        and not has_fixed_damage
        and effective_item == "enigma-berry"
        and (effectiveness or 0) > 1
    ):
        effects.append("enigma-berry")
    if (
        protection_multiplier > 0
        and not has_fixed_damage
        and effective_item in RESIST_BERRIES
        and (effectiveness or 0) > 1
    ):
        effects.append(str(effective_item))
    defender_types = {str(value).casefold() for value in defender_form.get("types", [])}
    if defender_side.get("leech_seed") and "grass" not in defender_types:
        effects.append("leech_seed")
    if defender_side.get("salt_cure"):
        effects.append("salt_cure")
    if defender_side.get("nightmare"):
        effects.append("nightmare")

    if (
        _move_recoil_fraction(move)
        and attacker_ability not in RECOIL_BLOCKING_ABILITIES
    ):
        effects.append("move_recoil")
    if (
        category in {"physical", "special"}
        and not has_fixed_damage
        and _life_orb_recoil_applies(
            move,
            attacker_ability,
            damage_item,
        )
    ):
        effects.append("life_orb")
    if _self_max_hp_loss(move, attacker_ability, 100):
        effects.append("self_hp_loss")
    move_properties = {str(value).casefold() for value in move.get("properties", [])}
    if (
        _move_is_contact(move, category)
        and attacker_ability not in CONTACT_SUPPRESSING_ABILITIES
        and effective_attacker_item not in CONTACT_SUPPRESSING_ITEMS
        and attacker_ability != "magic-guard"
    ):
        if defender_ability in CONTACT_DAMAGE_ABILITIES:
            effects.append(str(defender_ability))
        if effective_item in CONTACT_DAMAGE_ITEMS:
            effects.append(str(effective_item))
    return tuple(dict.fromkeys(effects))


def calculate_ko_summary(
    move: Mapping[str, Any],
    attacker_form: Mapping[str, Any],
    defender_form: Mapping[str, Any],
    attacker_stats: Mapping[str, int],
    defender_stats: Mapping[str, int],
    *,
    attacker_ability: str | None = None,
    defender_ability: str | None = None,
    attacker_item: str | None = None,
    defender_item: str | None = None,
    attacker_stat_stages: Mapping[str, int] | None = None,
    defender_stat_stages: Mapping[str, int] | None = None,
    attacker_burned: bool = False,
    defender_at_full_hp: bool = True,
    attacker_current_hp: int | None = None,
    defender_current_hp: int | None = None,
    battle_mode: str = "doubles",
    field_modifiers: Mapping[str, Any] | None = None,
    critical_hit: bool = False,
    critical_hit_count: int | None = None,
    selected_hit_count: int | None = None,
    max_hits: int = 20,
) -> dict[str, Any] | None:
    """Calculate the first possible KO and its exact chance.

    The simulation counts one use of a move as one hit in the UI.  A
    multi-hit move is expanded inside that use, including its selected or
    probabilistic hit count, per-hit Crit count, current target HP, one-use
    berries, and end-of-turn field recovery.  This keeps an Icicle Spear KO an
    OHKO when one use of the move is enough, rather than incorrectly treating
    each spear as a separate turn.
    """
    defender_hp = _max_hp(defender_stats)
    attacker_hp = _current_hp(attacker_current_hp, _max_hp(attacker_stats))
    defender_start_hp = _current_hp(defender_current_hp, defender_hp)
    if defender_hp <= 0:
        return None

    field = field_modifiers if isinstance(field_modifiers, Mapping) else {}
    move_effects = _move_effects(move)
    if critical_hit_count is not None:
        try:
            critical_hit_count = max(0, int(critical_hit_count))
        except (TypeError, ValueError):
            return None
    move_name = str(move.get("api_name") or "").casefold()
    room = _field_id(field.get("room"))
    gravity = bool(field.get("gravity"))
    attacker_side = _field_side(field, "attacker_side")
    defender_side = _field_side(field, "defender_side")
    effective_attacker_item = None if room == "magic-room" else attacker_item
    effective_defender_item = None if room == "magic-room" else defender_item
    attacker_ability_for_calculation = _calculation_ability(attacker_ability)
    defender_ability_for_grounding = _calculation_ability(defender_ability)
    defender_ability_for_calculation = _effective_defender_ability(
        attacker_ability_for_calculation,
        defender_ability_for_grounding,
    )
    attacker_grounded = _is_grounded(
        attacker_form,
        attacker_ability_for_calculation,
        effective_attacker_item,
        gravity,
    )
    defender_grounded = _is_grounded(
        defender_form,
        defender_ability_for_calculation,
        effective_defender_item,
        gravity,
    )
    target_starts_full = bool(defender_at_full_hp and defender_start_hp >= defender_hp)
    hazard_damage = 0
    hazard_details: tuple[tuple[str, int], ...] = ()
    if target_starts_full:
        hazard_damage, hazard_details = _entry_hazard_damage(
            defender_form,
            defender_hp,
            defender_ability_for_grounding,
            effective_defender_item,
            gravity,
            defender_side,
        )
    target_is_full_for_ability = bool(target_starts_full and hazard_damage == 0)
    effectiveness = calculate_effectiveness(
        move,
        attacker_form,
        defender_form,
        attacker_ability=attacker_ability,
        defender_ability=defender_ability,
        attacker_item=attacker_item,
        defender_item=defender_item,
        field_modifiers=field_modifiers,
        defender_at_full_hp=target_is_full_for_ability,
    )
    ko_category = str(move.get("category") or "status")
    if move_name == "shellsidearm":
        ko_category = _shell_sidearm_category(
            attacker_stats,
            defender_stats,
            attacker_stat_stages,
            defender_stat_stages,
        ) or "special"
    considered_effects = _ko_effect_keys(
        move,
        attacker_form,
        attacker_ability_for_calculation,
        effective_attacker_item,
        defender_form,
        defender_ability_for_grounding,
        effective_defender_item,
        ko_category,
        effectiveness,
        battle_mode,
        field_modifiers,
        target_is_full_for_ability,
        critical_hit=critical_hit,
        critical_hit_count=critical_hit_count,
    )

    def result(
        minimum_hits: int | None,
        chance: float | None,
        next_hits: int | None = None,
        next_chance: float | None = None,
    ) -> dict[str, Any]:
        normalized_chance = (
            None
            if chance is None
            else max(0.0, min(1.0, float(chance)))
        )
        return {
            "minimum_hits": minimum_hits,
            "chance": normalized_chance,
            "next_hits": next_hits,
            "next_chance": (
                None
                if next_chance is None
                else max(0.0, min(1.0, float(next_chance)))
            ),
            "effectiveness": effectiveness,
            "considered_effects": considered_effects,
            "hazard_damage": hazard_damage,
            "hazard_details": hazard_details,
        }

    starting_hp = max(0, defender_start_hp - hazard_damage)
    if starting_hp <= 0:
        return result(0, 1.0)

    weather = _field_id(field.get("weather"))
    weather_for_attacker = (
        None
        if _utility_umbrella_active(effective_attacker_item, room == "magic-room")
        or _weather_is_suppressed(
            attacker_ability_for_calculation,
            defender_ability_for_calculation,
        )
        else weather
    )
    weather_for_defender = (
        None
        if _utility_umbrella_active(effective_defender_item, room == "magic-room")
        or _weather_is_suppressed(
            attacker_ability_for_calculation,
            defender_ability_for_calculation,
        )
        else weather
    )
    if attacker_ability_for_calculation == "mega-sol" and not _weather_is_suppressed(
        attacker_ability_for_calculation,
        defender_ability_for_calculation,
    ):
        weather_for_attacker = "sun"
    move_type_for_charge, _ = _resolve_move_type(
        move,
        attacker_ability_for_calculation,
        _field_id(field.get("terrain")),
        weather_for_attacker,
        attacker_grounded,
        attacker_form,
        attacker_side,
    )
    charge_available = bool(attacker_side.get("charge"))
    charge_consumed_by_move = (
        charge_available
        and move_type_for_charge == "electric"
        and move_effects.get("fixed_damage") is None
        and not move_effects.get("dynamic_damage")
    )

    hit_count_distribution = _selected_multi_hit_distribution(
        move,
        attacker_ability,
        attacker_item,
        selected_hit_count,
        attacker_form=attacker_form,
        attacker_side=attacker_side,
    )
    if hit_count_distribution is None:
        hit_count_distribution = ((1, 1.0),)
    elif not hit_count_distribution:
        return result(None, None)

    # Include current HP and hit index in the cache.  Current HP matters for
    # both HP-dependent powers and target abilities such as Multiscale; the
    # hit index leaves room for callbacks such as Triple Kick to be added
    # without making the cache subtly stale.
    roll_cache: dict[
        tuple[str | None, str | None, int, bool, bool, int, bool],
        tuple[tuple[tuple[int, ...], float], ...] | None,
    ] = {}

    def rolls_for(
        attacker_item_id: str | None,
        defender_item_id: str | None,
        current_hp: int,
        at_full_hp: bool,
        charge_active: bool,
        hit_index: int,
        hit_is_critical: bool,
    ) -> tuple[tuple[tuple[int, ...], float], ...] | None:
        cache_key = (
            attacker_item_id,
            defender_item_id,
            current_hp,
            at_full_hp,
            charge_active,
            hit_index,
            hit_is_critical,
        )
        if cache_key not in roll_cache:
            calculation_field: Mapping[str, Any] = field
            if bool(attacker_side.get("charge")) != charge_active:
                calculation_field = dict(field)
                calculation_attacker_side = dict(attacker_side)
                calculation_attacker_side["charge"] = charge_active
                calculation_field["attacker_side"] = calculation_attacker_side
            roll_cache[cache_key] = _damage_roll_variants(
                move,
                attacker_form,
                defender_form,
                attacker_stats,
                defender_stats,
                attacker_ability=attacker_ability,
                defender_ability=defender_ability,
                attacker_item=attacker_item_id,
                defender_item=defender_item_id,
                attacker_stat_stages=attacker_stat_stages,
                defender_stat_stages=defender_stat_stages,
                attacker_burned=attacker_burned,
                defender_at_full_hp=at_full_hp,
                attacker_current_hp=attacker_hp,
                defender_current_hp=current_hp,
                battle_mode=battle_mode,
                field_modifiers=calculation_field,
                critical_hit=hit_is_critical,
                move_hit_index=hit_index,
                parental_bond_second_hit=(
                    hit_index == 1
                    and _parental_bond_applies(
                        move,
                        _calculation_ability(attacker_ability),
                    )
                ),
                allow_multi_hit=True,
            )
        return roll_cache[cache_key]

    sturdy_available = bool(
        defender_ability_for_calculation == "sturdy" and target_is_full_for_ability
    )

    # State values are (current HP, defender item, charge still available,
    # Sturdy still available, attacker item).  The attacker item is part of
    # the state because Schleuder consumes it after its first use.
    # probabilities are kept as floats because variable hit-count moves have
    # non-binary 35/35/15/15 probabilities.
    states: dict[tuple[int, str | None, bool, bool, str | None], float] = {
        (
            starting_hp,
            effective_defender_item,
            charge_available,
            sturdy_available,
            effective_attacker_item,
        ): 1.0,
    }
    type_effectiveness_applies = (
        move_effects.get("fixed_damage") is None
        and not move_effects.get("dynamic_damage")
    )

    first_success: tuple[int, float] | None = None
    for attack_number in range(1, max_hits + 1):
        next_states: dict[tuple[int, str | None, bool, bool, str | None], float] = {}
        successful_probability = 0.0
        for (
            state_hp,
            state_item,
            state_charge,
            state_sturdy,
            state_attacker_item,
        ), state_probability in states.items():
            for hit_count, hit_count_probability in hit_count_distribution:
                hit_states: dict[tuple[int, str | None, bool, str | None], float] = {
                    (
                        state_hp,
                        state_item,
                        state_sturdy,
                        state_attacker_item,
                    ): state_probability * hit_count_probability,
                }
                for hit_index in range(hit_count):
                    next_hit_states: dict[tuple[int, str | None, bool, str | None], float] = {}
                    if move_effects.get("always_critical"):
                        hit_is_critical = True
                    elif critical_hit_count is not None:
                        hit_is_critical = hit_index < critical_hit_count
                    else:
                        hit_is_critical = bool(critical_hit)
                    for (
                        current_hp,
                        current_item,
                        current_sturdy,
                        current_attacker_item,
                    ), hit_state_probability in hit_states.items():
                        variants = rolls_for(
                            current_attacker_item,
                            current_item,
                            current_hp,
                            bool(defender_at_full_hp and current_hp >= defender_hp),
                            state_charge,
                            hit_index,
                            hit_is_critical,
                        )
                        if variants is None:
                            return result(None, None)
                        if not variants:
                            return result(None, None)
                        for rolls, variant_probability in variants:
                            if not rolls:
                                return result(None, None)
                            roll_probability = (
                                hit_state_probability
                                * float(variant_probability)
                                / len(rolls)
                            )
                            for damage in rolls:
                                damage = int(damage)
                                new_hp = current_hp - damage
                                path_probability = roll_probability
                                sturdy_after_hit = current_sturdy
                                item_after_hit = current_item
                                if new_hp <= 0:
                                    if sturdy_after_hit and current_hp >= defender_hp:
                                        new_hp = 1
                                        sturdy_after_hit = False
                                    elif item_after_hit == FOCUS_SASH_ITEM and current_hp >= defender_hp:
                                        new_hp = 1
                                        item_after_hit = None
                                    else:
                                        successful_probability += path_probability
                                        continue
                                new_hp, new_item = _post_hit_berry_effects(
                                    new_hp,
                                    defender_hp,
                                    item_after_hit,
                                    effectiveness,
                                    damage,
                                    type_effectiveness_applies,
                                )
                                if move_name == "fling" and current_attacker_item:
                                    new_hp, _fling_recovered = _post_fling_item_effects(
                                        new_hp,
                                        defender_hp,
                                        current_attacker_item,
                                        effectiveness,
                                        damage,
                                    )
                                if (
                                    move_name == "knockoff"
                                    and damage > 0
                                    and _item_can_be_removed(current_item, defender_form)
                                ):
                                    new_item = None
                                next_key = (
                                    new_hp,
                                    new_item,
                                    sturdy_after_hit,
                                    current_attacker_item,
                                )
                                next_hit_states[next_key] = next_hit_states.get(next_key, 0.0) + path_probability
                    hit_states = next_hit_states
                    if not hit_states:
                        break

                for (
                    surviving_hp,
                    surviving_item,
                    surviving_sturdy,
                    surviving_attacker_item,
                ), path_probability in hit_states.items():
                    end_hp = _end_turn_hp_update(
                        surviving_hp,
                        defender_hp,
                        defender_form,
                        surviving_item,
                        _field_id(field.get("terrain")),
                        defender_grounded,
                        defender_side,
                        weather=weather_for_defender,
                        defender_ability=defender_ability_for_grounding,
                    )
                    if end_hp <= 0:
                        successful_probability += path_probability
                        continue
                    # Final Gambit consumes the user, so it cannot be reused
                    # if the first target survives.
                    if move_name == "finalgambit":
                        continue
                    next_charge = state_charge and not charge_consumed_by_move
                    next_attacker_item = (
                        None
                        if move_name == "fling"
                        else surviving_attacker_item
                    )
                    next_key = (
                        end_hp,
                        surviving_item,
                        next_charge,
                        surviving_sturdy,
                        next_attacker_item,
                    )
                    next_states[next_key] = next_states.get(next_key, 0.0) + path_probability

        if successful_probability > 0:
            if first_success is None:
                first_success = (attack_number, successful_probability)
                if not next_states:
                    return result(attack_number, successful_probability)
                states = next_states
                continue
            return result(
                first_success[0],
                first_success[1],
                attack_number,
                successful_probability,
            )
        if not next_states:
            break
        states = next_states

    if first_success is not None:
        return result(first_success[0], first_success[1])
    return result(None, None)


def ko_chance(
    rolls: tuple[int, ...] | list[int] | None,
    defender_hp: int,
    hits: int,
) -> float | None:
    """Return the exact chance that ``hits`` independent rolls KO the target."""
    if not rolls or defender_hp <= 0 or hits <= 0:
        return None
    distribution: dict[int, int] = {0: 1}
    for _ in range(hits):
        next_distribution: dict[int, int] = {}
        for subtotal, count in distribution.items():
            for damage in rolls:
                total = subtotal + int(damage)
                next_distribution[total] = next_distribution.get(total, 0) + count
        distribution = next_distribution
    successful = sum(count for subtotal, count in distribution.items() if subtotal >= defender_hp)
    return successful / (len(rolls) ** hits)


def minimum_ko_hits(rolls: tuple[int, ...] | list[int] | None, defender_hp: int) -> int | None:
    """Return the smallest number of equal hits that can mathematically KO."""
    if not rolls or defender_hp <= 0 or max(rolls) <= 0:
        return None
    hits = 1
    while hits * max(rolls) < defender_hp and hits < 20:
        hits += 1
    return hits if hits < 20 else None


def damage_percent_range(damage: tuple[int, int] | None, defender_hp: int) -> tuple[float, float] | None:
    """Convert raw damage to percentages of the target's maximum HP."""
    if damage is None or defender_hp <= 0:
        return None
    return damage[0] * 100 / defender_hp, damage[1] * 100 / defender_hp
