"""Consolidated semantic diff tests (entirely local fixtures)."""
from copy import deepcopy
import unittest

from tools import data_change_report as report


def fixture():
    def form(i, slug, name):
        return {"pokemon_id": i, "api_name": slug, "name_de": name, "name_en": slug,
                "types": ["grass"], "base_stats": {"hp": 45, "spe": 45},
                "weight_kg": 6.9, "abilities": [{"api_name": "overgrow", "name_en": "Overgrow",
                    "name_de": "Notdünger", "slot": 1, "is_hidden": False}], "sprites": {}}
    def species(i, slug, name):
        return {"dex": i, "api_name": slug, "name_de": name, "name_en": slug,
                "forms": [form(i, slug, name)]}
    def move(i, slug, name):
        return {"move_id": i, "api_name": slug, "name_de": name,
                "power": 50, "accuracy": 100, "pp": 10, "priority": 0,
                "type": "grass", "category": "special", "properties": ["protect", "mirror"],
                "values_source": "champions", "effects": {"summary_en": "Hits the target",
                    "summary_de": "Trifft das Ziel", "stat_changes": {"def": -1},
                    "callback_fields": ["onHit"]}, "source": {"commit": "old"}}
    def item(i, slug, regs):
        return {"item_id": i, "api_name": slug, "name_de": slug, "legal_in_regulations": regs,
                "description_en": "Restores HP.", "description_de": "Heilt KP.",
                "mechanics": {"status": "structured", "rules": [{"heal": 25}],
                              "source": {"mod": "champions"}},
                "source": {"showdown_commit": "old"}}
    return {
        "pokemon_v2": [species(1, "bulbasaur", "Bisasam"), species(2, "ivysaur", "Bisaknosp")],
        "abilities": [{"ability_id": 65, "api_name": "overgrow", "name_de": "Notdünger",
                       "name_en": "Overgrow", "description_en": "Boosts Grass attacks.",
                       "description_de": "Verstärkt Pflanzen-Attacken.",
                       "showdown_rating": 2, "source": {"showdown_commit": "old", "showdown_effect_hash": "oldhash"}}],
        "moves": [move(1, "test-one", "Test-Attacke 1"), move(2, "test-two", "Test-Attacke 2")],
        "items": [item(10, "test-berry", ["reg-m-d", "reg-m-c"]), item(11, "test-orb", ["reg-m-c"])],
        "learnsets": [
            {"pokemon_id": 1, "api_name": "bulbasaur", "name_de": "Bisasam", "move_ids": [1],
             "learnset_source": "champions"},
            {"pokemon_id": 2, "api_name": "ivysaur", "name_de": "Bisaknosp", "move_ids": [2],
             "learnset_source": "champions"}],
        "regulations": {"current_regulation_id": "reg-m-d", "source": {"commit": "old"},
                        "regulations": [{"id": "reg-m-d", "pokemon_ids": [1], "status": "current"},
                                        {"id": "reg-m-c", "pokemon_ids": [1, 2], "status": "expired"}]},
        "usage_stats": {"current_regulation_id": "reg-m-d", "formats": {}, "source": {}},
    }


def compare(a, b):
    return report.build_report(a, b, commit="new", run_id="test-run")


class DataChangeReportTests(unittest.TestCase):
    def setUp(self):
        self.old = fixture()
        self.new = deepcopy(self.old)

    def test_equal_catalogs_no_changes(self):
        result = compare(self.old, self.new)
        for section in result["sections"].values():
            self.assertFalse(any(section["counts"].values()))
        self.assertIn("Keine geänderten Dateien", report.render_markdown(result))

    def test_source_commit_and_rating_only(self):
        self.new["abilities"][0]["source"]["showdown_commit"] = "new"
        self.new["abilities"][0]["showdown_rating"] = 3
        self.new["moves"][0]["source"]["commit"] = "new"
        self.new["items"][0]["mechanics"]["source"]["mod"] = "gen9"
        result = compare(self.old, self.new)
        for key in ("abilities", "moves", "items"):
            self.assertEqual(result["sections"][key]["counts"]["metadata_only"], 1)
            self.assertFalse(result["sections"][key]["entries"])

    def test_effect_fingerprint_is_review_even_if_text_identical(self):
        self.new["abilities"][0]["source"]["showdown_effect_hash"] = "newhash"
        rec = compare(self.old, self.new)["sections"]["abilities"]["entries"][0]
        self.assertEqual(rec["categories"], ["review"])
        self.assertEqual(rec["fields"][0]["field"], "source.showdown_effect_hash")
        self.assertEqual(rec["scope_after"], "current")

    def test_translation_not_mechanics_and_no_duplicate_reference_change(self):
        self.new["abilities"][0]["name_de"] = "Neuer Name"
        self.new["abilities"][0]["description_de"] = "Neue Übersetzung."
        self.new["pokemon_v2"][0]["forms"][0]["abilities"][0]["name_de"] = "Neuer Name"
        result = compare(self.old, self.new)
        self.assertEqual(result["sections"]["abilities"]["by_category"], {"localization": 1})
        self.assertFalse(result["sections"]["pokemon"]["entries"])

    def test_stats_power_and_priority_delta_with_no_buff_claim(self):
        self.new["pokemon_v2"][0]["forms"][0]["base_stats"]["spe"] = 55
        self.new["moves"][0]["power"] = 60
        self.new["moves"][0]["priority"] = -1
        self.new["moves"][0]["accuracy"] = 95
        self.new["moves"][0]["effects"]["stat_changes"]["def"] = -2
        result = compare(self.old, self.new)
        mon = result["sections"]["pokemon"]["entries"][0]
        self.assertEqual(mon["fields"][0], {"field": "base_stats.spe", "category": "mechanics",
                                          "before": 45, "after": 55, "delta": 10})
        changes = {f["field"]: f for f in result["sections"]["moves"]["entries"][0]["fields"]}
        self.assertEqual(changes["power"]["delta"], 10)
        self.assertEqual(changes["priority"]["delta"], -1)
        self.assertEqual(changes["accuracy"]["delta"], -5)
        self.assertEqual(changes["effects.stat_changes.def"]["delta"], -1)
        markdown = report.render_markdown(result)
        self.assertIn("45 → 55 (+10)", markdown)
        self.assertIn("50 → 60 (+10)", markdown)

    def test_items_rules_and_effect_descriptions_distinguished(self):
        self.new["items"][0]["mechanics"]["rules"][0]["heal"] = 33
        self.new["items"][0]["description_en"] = "Restores more HP."
        rec = compare(self.old, self.new)["sections"]["items"]["entries"][0]
        self.assertEqual(rec["categories"], ["mechanics", "review"])

    def test_move_callback_and_unknown_field_review(self):
        self.new["moves"][0]["effects"]["callback_fields"].append("onTryHit")
        self.new["moves"][0]["a_future_field"] = True
        rec = compare(self.old, self.new)["sections"]["moves"]["entries"][0]
        self.assertEqual(rec["categories"], ["review"])
        self.assertTrue(rec["fields"][0]["before_missing"])

    def test_move_pool_deltas_use_localized_names_and_historical_scope(self):
        self.new["learnsets"][1]["move_ids"] = [1]
        rec = compare(self.old, self.new)["sections"]["learnsets"]["entries"][0]
        self.assertEqual(rec["scope_before"], "historical_only")
        self.assertEqual(rec["moves"]["added"][0]["name_de"], "Test-Attacke 1")
        self.assertEqual(rec["moves"]["removed"][0]["name_de"], "Test-Attacke 2")

    def test_new_regulation_transition_not_against_empty_pool(self):
        self.new["regulations"]["current_regulation_id"] = "reg-m-e"
        self.new["regulations"]["regulations"].insert(0, {"id": "reg-m-e", "pokemon_ids": [1, 2], "status": "current"})
        self.new["regulations"]["regulations"][1]["status"] = "expired"
        self.new["items"][0]["legal_in_regulations"].append("reg-m-e")
        self.new["items"][1]["legal_in_regulations"].append("reg-m-e")
        result = compare(self.old, self.new)
        transition = result["current_transition"]
        self.assertEqual(transition["before"], "reg-m-d")
        self.assertEqual([x["id"] for x in transition["pokemon"]["added"]], [2])
        self.assertEqual([x["id"] for x in transition["items"]["added"]], [11])
        pool = next(r for r in result["regulation_pools"] if r["id"] == "reg-m-e")
        self.assertEqual(pool["pokemon"]["after_count"], 2)
        self.assertEqual(len(pool["pokemon"]["added"]), 2)
        self.assertEqual(len(result["regulation_pools"]), 1)

    def test_regulation_item_change_even_when_reg_record_unchanged(self):
        self.new["items"][1]["legal_in_regulations"].append("reg-m-d")
        result = compare(self.old, self.new)
        self.assertFalse(result["sections"]["regulations"]["entries"])
        self.assertEqual(result["regulation_pools"][0]["items"]["added"][0]["id"], 11)

    def test_order_of_set_like_fields_does_not_create_noise(self):
        self.new["moves"][0]["properties"].reverse()
        self.new["items"][0]["legal_in_regulations"].reverse()
        self.new["regulations"]["regulations"][1]["pokemon_ids"].reverse()
        result = compare(self.old, self.new)
        self.assertTrue(all(not s["entries"] for s in result["sections"].values()))

    def test_new_move_record_existing_identity_and_scope(self):
        new = deepcopy(self.new["moves"][0])
        new.update(move_id=3, api_name="new", name_de="Neu")
        self.new["moves"].append(new)
        self.new["learnsets"][0]["move_ids"].append(3)
        rec = compare(self.old, self.new)["sections"]["moves"]["entries"][0]
        self.assertEqual(rec["action"], "added")
        self.assertEqual(rec["scope_after"], "current")
        self.assertEqual(rec["details"]["power"], 50)
        self.assertIn("review", rec["categories"])

    def test_usage_and_sprite_separate(self):
        self.new["usage_stats"]["formats"]["reg-m-d"] = {"month": "2026-12", "entries": [{"pokemon_id": 1}]}
        result = report.build_report(self.old, self.new, commit="new", run_id="test",
                                     changed_files=["assets/sprites/home/normal/example.png"])
        self.assertEqual(result["usage"]["datasets"][0]["after"]["entries"], 1)
        self.assertEqual(len(result["new_sprites"]), 1)
        self.assertTrue(all(not s["entries"] for s in result["sections"].values()))

    def test_inputs_not_mutated(self):
        before, after = deepcopy(self.old), deepcopy(self.new)
        compare(self.old, self.new)
        self.assertEqual(self.old, before)
        self.assertEqual(self.new, after)


if __name__ == "__main__":
    unittest.main()
