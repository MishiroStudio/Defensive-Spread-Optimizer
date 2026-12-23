"""Persistent mechanics review and data-driven item damage tests."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from tools import check_calculator_mechanics as audit
from apps.desktop.tools.damage_calculator import calculations as calc
from test_data_change_report import fixture

ROOT = Path(__file__).resolve().parents[1]


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.data = fixture()
        self.baseline = audit.make_baseline(self.data, {})
        self.changes = deepcopy(self.data)

    def review(self):
        return audit.build_review(self.changes, self.baseline, {})

    def test_no_pending_on_unchanged_data(self):
        self.assertEqual(self.review()["pending_count"], 0)

    def test_translation_and_provenance_no_noise(self):
        self.changes["abilities"][0]["name_de"] = "New"
        self.changes["abilities"][0]["description_de"] = "New"
        self.changes["abilities"][0]["source"]["showdown_commit"] = "new"
        self.changes["moves"][0]["effects"]["summary_de"] = "New"
        self.assertEqual(self.review()["pending_count"], 0)

    def test_simple_move_power_is_data_driven(self):
        self.data["moves"][0]["effects"]["callback_fields"] = []
        self.changes = deepcopy(self.data)
        self.baseline = audit.make_baseline(self.data, {})
        self.changes["moves"][0]["power"] = 70
        self.assertEqual(self.review()["pending_count"], 0)

    def test_dynamic_move_power_requires_review(self):
        self.changes["moves"][0]["power"] = 70
        result = self.review()
        self.assertEqual(result["champions_pending_count"], 1)
        self.assertEqual(result["pending"][0]["key"], "moves:test-one")
        self.assertEqual(result["pending"][0]["fields"][0]["after"], 70)

    def test_description_and_hash_changes_require_review(self):
        self.changes["abilities"][0]["source"]["showdown_effect_hash"] = "newhash"
        result = self.review()
        self.assertEqual(result["pending"][0]["key"], "abilities:overgrow")
        self.assertEqual(result["pending"][0]["fields"][0]["field"], "effect_text_fingerprint")

    def test_persistent_until_explicit_accept(self):
        self.changes["items"][0]["mechanics"]["rules"][0]["heal"] = 30
        self.changes["abilities"][0]["description_en"] = "Changed effect"
        self.assertEqual(self.review()["pending_count"], 2)
        accepted = audit.accept_entries(self.baseline, self.changes, {}, ["items:test-berry"])
        self.assertEqual(audit.build_review(self.changes, accepted, {})["pending_count"], 1)
        self.assertEqual(self.review()["pending_count"], 2)
        with self.assertRaises(ValueError):
            audit.accept_entries(self.baseline, self.changes, {}, ["moves:unknown"])

    def test_newly_legal_existing_catalog_entry(self):
        self.data["items"][1]["legal_in_regulations"] = []
        self.baseline = audit.make_baseline(self.data, {})
        result = self.review()
        self.assertEqual(result["pending"][0]["key"], "items:test-orb")
        self.assertIn("new_champions_context", result["pending"][0]["reasons"])
        self.assertEqual(result["pending"][0]["scope"], "historical_only")

    def test_new_regulation_with_same_union_no_review(self):
        self.changes["regulations"]["current_regulation_id"] = "reg-m-c"
        self.assertEqual(self.review()["pending_count"], 0)

    def test_known_code_locations_are_hints(self):
        refs = audit.code_locations(ROOT)
        self.assertTrue(any("calculations.py" in r["file"] for r in refs["lifeorb"]))
        self.assertTrue(refs["toughclaws"])


class StructuredItemTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.items = {r["api_name"]: r for r in json.loads((ROOT / "data/items.json").read_text())}
        cls.move = {"api_name": "example", "power": 90, "category": "special", "type": "fairy",
                    "properties": [], "effects": {}}
        cls.attacker = {"types": ["normal"]}
        cls.defender = {"types": ["normal"]}
        cls.stats = {"hp": 160, "atk": 120, "def": 120, "spa": 120, "spd": 120, "spe": 120}

    def boost(self, item, category="special", move_type="fairy", effectiveness=1, record=None):
        return calc._structured_outgoing_item_multiplier(
            item, {"item_data": self.items[item] if record is None else record},
            category, move_type, effectiveness)

    def ratio(self, item):
        rule = next(r for r in self.items[item]["mechanics"]["rules"]
                    if r["type"] == "damage-multiplier" and r.get("target") == "outgoing-damage")
        return rule["multiplier"]["numerator"] / rule["multiplier"]["denominator"]

    def test_life_orb_exact_ratio_and_no_double_application(self):
        self.assertEqual(self.boost("life-orb"), self.ratio("life-orb"))
        factors = dict(calc.calculate_damage_multipliers(
            self.move, self.attacker, self.defender, self.stats, self.stats,
            attacker_item="life-orb", field_modifiers={"attacker_side": {"item_data": self.items["life-orb"]}}))
        self.assertEqual(factors["item:life-orb"], self.ratio("life-orb"))

    def test_fairy_feather_type_match(self):
        self.assertEqual(self.boost("fairy-feather"), self.ratio("fairy-feather"))
        self.assertEqual(self.boost("fairy-feather", move_type="water"), 1)
        plain = calc.calculate_damage_rolls(self.move, self.attacker, self.defender, self.stats, self.stats)
        boosted = calc.calculate_damage_rolls(
            self.move, self.attacker, self.defender, self.stats, self.stats, attacker_item="fairy-feather",
            field_modifiers={"attacker_side": {"item_data": self.items["fairy-feather"]}})
        self.assertGreater(min(boosted), min(plain))

    def test_expert_belt_and_category_condition(self):
        self.assertEqual(self.boost("expert-belt", effectiveness=2), self.ratio("expert-belt"))
        self.assertEqual(self.boost("expert-belt"), 1)
        self.assertEqual(self.boost("muscle-band", category="physical"), self.ratio("muscle-band"))
        self.assertEqual(self.boost("muscle-band", category="special"), 1)

    def test_changed_rule_changes_damage_not_hardcoded(self):
        record = deepcopy(self.items["life-orb"])
        record["mechanics"]["rules"][0]["multiplier"] = {"numerator": 2, "denominator": 1}
        self.assertEqual(self.boost("life-orb", record=record), 2)
        factors = dict(calc.calculate_damage_multipliers(
            self.move, self.attacker, self.defender, self.stats, self.stats,
            attacker_item="life-orb", field_modifiers={"attacker_side": {"item_data": record}}))
        self.assertEqual(factors["item:life-orb"], 2)

    def test_unsupported_conditions_mismatched_record_and_choice_fallback(self):
        record = deepcopy(self.items["life-orb"])
        record["mechanics"]["rules"][0]["conditions"]["unknown"] = True
        self.assertIsNone(self.boost("life-orb", record=record))
        self.assertIsNone(self.boost("life-orb", record=self.items["expert-belt"]))
        self.assertIsNone(self.boost("choice-band"))
        self.assertEqual(calc._attack_item_multiplier("choice-band", "physical"), 1.5)

    def test_fixed_power_is_read_directly(self):
        before = calc.calculate_damage_rolls(self.move, self.attacker, self.defender, self.stats, self.stats)
        changed = dict(self.move, power=self.move["power"] + 20)
        after = calc.calculate_damage_rolls(changed, self.attacker, self.defender, self.stats, self.stats)
        self.assertGreater(min(after), min(before))
        self.assertGreater(max(after), max(before))

    def test_magic_room_disables_structured_multiplier(self):
        kwargs = {"attacker_item": "life-orb",
                  "field_modifiers": {"room": "magic-room", "attacker_side": {"item_data": self.items["life-orb"]}}}
        actual = calc.calculate_damage_rolls(self.move, self.attacker, self.defender, self.stats, self.stats, **kwargs)
        expected = calc.calculate_damage_rolls(self.move, self.attacker, self.defender, self.stats, self.stats)
        self.assertEqual(actual, expected)


if __name__ == "__main__":
    unittest.main()
