"""Cordy's Lab — additional Champions item mechanics, version 1.

Declarative catalog rules, not a battle engine. Reviewed against the
Champions snapshot at 8d01c971dc3896917e331e34fa43fe266fc71f93.
"""
from __future__ import annotations

import hashlib


def fraction(n, d):
    return {"numerator": n, "denominator": d}


def rule(kind, trigger, **kwargs):
    return {"type": kind, "trigger": trigger, **kwargs}


def stat(stat):
    return rule("stat-multiplier", "calculate-stat", stat=stat, multiplier=fraction(3, 2))


def choice(stat_name):
    return [stat(stat_name), rule("choice-lock", "after-first-move-selected", lock_to="first-executed-move")]


def boost(trigger, stages, **conditions):
    return rule("boost-stat-stages", trigger, stages=stages, conditions=conditions, consume_item=True)


def seed(terrain, stat_name):
    return [boost("on-terrain-present", {stat_name: 1}, terrain=terrain)]


# Stable PokéAPI identifiers, including 'stick' (Showdown: leek).
# German fallback descriptions are explicit translations of the pinned EN effects.
DE = {
    "choice-band": "Erhöht den Angriff des Trägers auf das 1,5-Fache. Es kann nur die zuerst ausgeführte Attacke gewählt werden.",
    "stick": "Erhöht bei Porenta (einschliesslich Galar-Porenta) und Lauchzelot die Volltrefferquote um zwei Stufen.",
    "toxic-orb": "Versucht am Ende jeder Runde, den Träger schwer zu vergiften.",
    "flame-orb": "Versucht am Ende jeder Runde, den Träger zu verbrennen.",
    "choice-specs": "Erhöht den Spezial-Angriff des Trägers auf das 1,5-Fache. Es kann nur die zuerst ausgeführte Attacke gewählt werden.",
    "rocky-helmet": "Wird der Träger von einer Kontaktattacke getroffen, verliert der Angreifer 1/6 seiner maximalen KP.",
    "air-balloon": "Der Träger ist gegen Boden-Attacken immun, solange er schwebt. Der Ballon platzt, wenn der Träger getroffen wird.",
    "red-card": "Überlebt der Träger einen Treffer, wird der Angreifer gegen ein zufälliges verfügbares Pokémon seines Teams ausgewechselt. Einmalig.",
    "binding-band": "Teilweise festsetzende Attacken des Trägers verursachen pro Runde 1/6 statt 1/8 der maximalen KP des Ziels.",
    "eject-button": "Überlebt der Träger einen Treffer, wird er sofort gegen ein ausgewähltes verfügbares Pokémon ausgewechselt. Einmalig.",
    "normal-gem": "Verstärkt die erste erfolgreiche Normal-Attacke des Trägers auf das 1,3-Fache ihrer Stärke. Einmalig.",
    "weakness-policy": "Wird der Träger sehr effektiv getroffen, steigen Angriff und Spezial-Angriff um je zwei Stufen. Einmalig.",
    "assault-vest": "Erhöht die Spezial-Verteidigung des Trägers auf das 1,5-Fache. Es können nur schädigende Attacken gewählt werden.",
    "adrenaline-orb": "Erhöht die Initiative des Trägers um eine Stufe, wenn Bedroher auf ihn einwirkt. Einmalig.",
    "terrain-extender": "Ein vom Träger erzeugtes Elektro-, Gras-, Nebel- oder Psychofeld hält acht statt fünf Runden.",
    "electric-seed": "Erhöht bei Elektrofeld die Verteidigung des Trägers um eine Stufe. Einmalig.",
    "psychic-seed": "Erhöht bei Psychofeld die Spezial-Verteidigung des Trägers um eine Stufe. Einmalig.",
    "misty-seed": "Erhöht bei Nebelfeld die Spezial-Verteidigung des Trägers um eine Stufe. Einmalig.",
    "grassy-seed": "Erhöht bei Grasfeld die Verteidigung des Trägers um eine Stufe. Einmalig.",
    "mirror-herb": "Kopiert positive Statuswertänderungen eines gegnerischen Pokémon. Einmalig.",
}


def mechanics_for(api_name):
    """Return fresh portable rules. Unknown items are deliberately not handled."""
    table = {
        "choice-band": (["choice-lock", "stat-boost"], choice("attack")),
        "choice-specs": (["choice-lock", "stat-boost"], choice("special-attack")),
        "stick": (["critical-hit", "species-specific"], [rule("critical-hit-stage-modifier", "calculate-critical-hit-rate", stages=2, conditions={"holder_base_species": ["farfetchd", "sirfetchd"]})]),
        "toxic-orb": (["status", "end-of-turn"], [rule("inflict-status", "end-of-turn", target="holder", status="bad-poison", conditions={"respect_status_immunity": True})]),
        "flame-orb": (["status", "end-of-turn"], [rule("inflict-status", "end-of-turn", target="holder", status="burn", conditions={"respect_status_immunity": True})]),
        "rocky-helmet": (["contact", "hp-loss"], [rule("hp-loss", "after-contact-hit", target="attacker", amount={"kind": "fraction", "value": fraction(1, 6), "basis": "attacker-base-max-hp"}, conditions={"requires_contact": True, "respect_indirect_damage_immunity": True})]),
        "air-balloon": (["ground-immunity", "consumable"], [rule("airborne-holder", "determine-grounded-state", conditions={"respect_grounding_effects": True}), rule("remove-item", "after-damaging-hit-or-substitute-hit", target="holder", consume_item=True)]),
        "red-card": (["switching", "consumable"], [rule("force-switch", "after-damaging-move", target="attacker", replacement="random-ally", conditions={"holder_survives": True, "attacker_has_available_ally": True, "attacker_is_active": True, "attacker_survives": True, "no_pending_forced_switch": True}, consume_even_if_drag_out_blocked=True, consume_item=True)]),
        "binding-band": (["trapping", "hp-loss"], [rule("partial-trap-damage-override", "partial-trap-residual", amount={"kind": "fraction", "value": fraction(1, 6), "basis": "target-base-max-hp"})]),
        "eject-button": (["switching", "consumable"], [rule("force-switch", "after-damaging-move", target="holder", replacement="chosen-ally", conditions={"holder_survives": True, "holder_has_available_ally": True, "excludes_future_move": True, "no_pending_switch": True}, cancel_attacker_switch_on_use=True, consume_item=True)]),
        "normal-gem": (["damage-boost", "type-boost", "consumable"], [rule("base-power-multiplier", "modify-base-power", multiplier=fraction(5325, 4096), conditions={"move_types": ["normal"], "move_categories": ["physical", "special"], "requires_successful_primary_hit": True, "excludes_self_target": True, "excludes_pledge_combo": True}, duration="current-move", consume_item=True)]),
        "weakness-policy": (["stat-boost", "consumable"], [boost("after-damaging-hit", {"attack": 2, "special-attack": 2}, requires_super_effective=True)]),
        "assault-vest": (["stat-boost", "move-restriction"], [stat("special-defense"), rule("restrict-move-selection", "select-move", allowed_categories=["physical", "special"])]),
        "adrenaline-orb": (["stat-boost", "consumable"], [boost("after-stat-stage-change", {"speed": 1}, source_ability="intimidate", holder_speed_below_max=True, attack_change_not_zero=True)]),
        "terrain-extender": (["duration", "terrain"], [rule("duration-override", "create-field-effect", effects=["electric-terrain", "grassy-terrain", "misty-terrain", "psychic-terrain"], turns=8)]),
        "electric-seed": (["stat-boost", "terrain", "consumable"], seed("electric-terrain", "defense")),
        "psychic-seed": (["stat-boost", "terrain", "consumable"], seed("psychic-terrain", "special-defense")),
        "misty-seed": (["stat-boost", "terrain", "consumable"], seed("misty-terrain", "special-defense")),
        "grassy-seed": (["stat-boost", "terrain", "consumable"], seed("grassy-terrain", "defense")),
        "mirror-herb": (["stat-boost", "consumable"], [rule("copy-stat-stage-increases", "after-opposing-stat-stage-increase", target="holder", consume_item=True)]),
    }
    return table.get(api_name)


def fingerprint(text):
    return hashlib.sha256(" ".join(text.split()).encode()).hexdigest()


def reviewed_rules(item):
    """Only reuse curated rules when the effect text still matches the reviewed source."""
    name = item["api_name"]
    if name not in DE:
        return None
    if fingerprint(item.get("showdown_description_en", "")) != REVIEWED_EFFECT_HASHES[name]:
        return None
    return mechanics_for(name)


REVIEWED_EFFECT_HASHES = {'choice-band': '4fc533ee30d68ee411801da7dbb5af67ae2db9f97413d8ef2199d48ec3a768c8', 'stick': '6937a7b8aa7b2e2b4f6a3c1e9492227fc4329bd08523efe4313770141b48a704', 'toxic-orb': '230d50b2a3b2d08287f3e69d892346d1cfbc68aad371af7831e2871fee8a099a', 'flame-orb': 'ff7b3e4b14f74ce0e5eef3cbf79fa0815ce55b7766ca8ddc421a20c0e7b8d5bf', 'choice-specs': 'fd8f42a20c610f311c74cff30c3df981c601aef53fec8fec758c57a8b55a33b7', 'rocky-helmet': '301e368918538c15863d3497ed6b2bd6b5d9063ab6000110f3241904dc21c13c', 'air-balloon': 'f3e2c6217e76a68ed139692fa77dfa2cf38a82f79dd52686dd38940fdb4f6df2', 'red-card': '3f68b5e1fb3ccca9c8ad6ccad1f0c32c15c4052bb3ba78dbf2a913be8ebffa16', 'binding-band': 'e4bacae2d8856e9dbf1e23fdbc3d0f5ee1ef09f6c43c550766755719e2dc4476', 'eject-button': 'c5aefa869e48c1b9283bb479f03f4549e80ed788d867aaa23b2e70e80d3105d5', 'normal-gem': '5a350e8d102ba104fac4941aeb2ad4fd1f0894dc1298896b994df352bc1eef6f', 'weakness-policy': 'c3e85c5264ec3fba28131a766594a6c14f72dfcd711c7aecd7a2e3b9835b5879', 'assault-vest': 'da9a182d4c37c80e4c5a34e0ebe836da986ab317561e0ccb4a06988a4cad96d8', 'adrenaline-orb': '69bc93f353ed00d3499dce3f3260f8f134ac885d9a8ba0e0511911929f82563a', 'terrain-extender': 'fb49cafb380bc346e0c104af046344d7a17bdaf46b30233e6882eb9aec9c6263', 'electric-seed': '61cc018b9ed0561a9c43f32ae76eb97ee7e1a57a7dfc7fdb5e1c6860c695f745', 'psychic-seed': '11618512bfe1a578613b9e68a23295607bd1ffd4eb5f0ca925b31b3abbd41436', 'misty-seed': '93fb3fafd999044d5e060482c3fe825bee27a8fb9e4fa826bce2aace5b174266', 'grassy-seed': 'ccd8f6830b740e4846a8d94605fd4e36726be2e82e81fc7edbf91d3f35d0f093', 'mirror-herb': '00d4c1f86fc74459d8e8a4fbef9d8d2c4fa017302bf4d8165395d2fb5659dfe2'}
