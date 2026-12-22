"""Regression tests for the full Showdown-centered item importer (step 3b)."""
from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from tools.import_items import import_items, validate_items
from tools.import_items_showdown import migrate_catalog

ROOT = Path(__file__).resolve().parents[1]
COMMIT = "8d01c971dc3896917e331e34fa43fe266fc71f93"


def make_snapshot(items):
    return {
        "schema_version": 1, "mod": "champions", "commit": COMMIT,
        "tables": {**{key: {"fixture": {"data": {}, "text": {"en": {}, "de_status": {}}}}
                     for key in ("Pokedex", "Moves", "Abilities")},
                   "Items": items},
        "learnsets": {"fixture": {}}, "type_chart": {"fixture": {}},
        "natures": {"fixture": {}}, "names": {"fixture": {}},
        "format_candidates": [{"id": "fixture"}],
    }


def entry(item, *, short_desc=None, de_desc=None, de_name=None, extra_data=None):
    data = {"name": item["name_en"], "num": item["showdown_num"],
            "isBerry": item["item_class"] == "berry", "isChoice": item["is_choice_item"],
            "itemUser": item["restricted_to"], "megaStone": item["mega_stone"]}
    data.update(extra_data or {})
    description = short_desc or item["mechanics"]["summary_en"]
    return {
        "data": data, "omitted_callbacks": ["onUpdate", "fling.effect"],
        "text": {"en": {"name": item["name_en"], "shortDesc": description},
                 "de": {"name": de_name or item["name_de"], "shortDesc": de_desc or description},
                 "de_status": {"name": "showdown_de" if de_name else "english_fallback",
                               "shortDesc": "showdown_de" if de_desc else "english_fallback"}},
    }


class FullItemMigrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = {i["api_name"]: i for i in json.loads((ROOT / "data/items.json").read_text())}
        cls.regulations = json.loads((ROOT / "data/regulations.json").read_text())
        cls.reg_ids = {reg["id"] for reg in cls.regulations["regulations"]}

    def item(self, name):
        return copy.deepcopy(self.catalog[name])

    def test_showdown_localization_priority_and_identity(self):
        item = self.item("sitrus-berry")
        result, report = migrate_catalog([item], make_snapshot({"sitrusberry":
            entry(item, de_desc="Deutscher Effekt aus dem Snapshot.", de_name="Tsitrubeere",
                  extra_data={"fling": {"basePower": 10}})}), self.regulations)
        self.assertFalse(report["blockers"])
        after = result[0]
        self.assertEqual(after["description_de"], "Deutscher Effekt aus dem Snapshot.")
        self.assertEqual(after["source"]["field_sources"]["description_de"], "showdown_de")
        self.assertEqual(after["item_id"], item["item_id"])
        self.assertEqual(after["legal_in_games"], item["legal_in_games"])
        self.assertEqual(after["legal_in_regulations"], item["legal_in_regulations"])
        self.assertEqual(after["mechanics"]["rules"], item["mechanics"]["rules"])
        self.assertEqual(after["callback_fields"], ["onUpdate"])
        validate_items(result, self.reg_ids)

    def test_english_fallback_is_not_mislabeled_as_german(self):
        item = self.item("sitrus-berry")
        item["description_de"] = "Präzise deutsche Bestandsbeschreibung."
        result, report = migrate_catalog([item], make_snapshot({"sitrusberry": entry(item)}), self.regulations)
        self.assertFalse(report["blockers"])
        self.assertEqual(result[0]["description_de"], item["description_de"])
        self.assertEqual(result[0]["source"]["field_sources"]["description_de"], "existing_catalog_de")
        self.assertFalse(result[0]["description_de_is_fallback"])
        self.assertEqual(result[0]["fling_power"], item["fling_power"])

    def test_known_localization_conflict_keeps_current_catalog_name(self):
        berry, item = self.item("sitrus-berry"), self.item("dragon-scale")
        result, report = migrate_catalog([berry, item], make_snapshot({
            "sitrusberry": entry(berry), "dragonscale": entry(item, de_name="Drachenhaut",
                extra_data={"isNonstandard": "Past"})}), self.regulations)
        self.assertFalse(report["blockers"])
        self.assertEqual(result[1]["name_de"], "Drachenschuppe")
        self.assertEqual(report["name_conflicts"][0]["showdown_de"], "Drachenhaut")

    def test_typography_only_does_not_change_mechanics(self):
        item = self.item("life-orb")
        item["mechanics"]["summary_en"] = item["mechanics"]["summary_en"].replace("×", "x")
        snapshot = make_snapshot({"lifeorb": entry(item, short_desc=item["mechanics"]["summary_en"].replace("x damage", "× damage"))})
        result, report = migrate_catalog([item], snapshot, self.regulations)
        self.assertFalse(report["blockers"])
        self.assertEqual(result[0]["mechanics"]["rules"], item["mechanics"]["rules"])

    def test_changed_buff_needs_review(self):
        item = self.item("life-orb")
        result, report = migrate_catalog([item], make_snapshot({"lifeorb": entry(item,
            short_desc="Holder's attacks do double damage.")}), self.regulations)
        self.assertTrue(report["blockers"])
        self.assertTrue(result[0]["description_de_is_fallback"])
        self.assertEqual(len(report["review_items"]), 1)

    def test_mega_mapping_updates_declarative_transformations(self):
        item = self.item("greninjite")
        item["mega_stone"] = {"greninja": "greninjamega"}
        snapshot = make_snapshot({"greninjite": entry(item, extra_data={"megaStone": {
            "Greninja": "Greninja-Mega", "Greninja-Bond": "Greninja-Mega"}})})
        result, report = migrate_catalog([item], snapshot, self.regulations)
        self.assertFalse(report["blockers"])
        actual = result[0]["mega_stone"]
        self.assertEqual(actual["greninjabond"], "greninjamega")
        rule = result[0]["mechanics"]["rules"][0]
        self.assertIn({"from": "greninjabond", "to": "greninjamega"}, rule["transformations"])

    def test_unknown_item_and_changed_showdown_number_block(self):
        item = self.item("life-orb")
        snapshot = make_snapshot({"lifeorb": entry(item, extra_data={"num": 0}),
                                  "newitem": entry(item, extra_data={"num": 9999})})
        _, report = migrate_catalog([item], snapshot, self.regulations)
        self.assertEqual(report["new_mod_available_items"], ["newitem"])
        self.assertTrue(any("number mismatch" in msg for msg in report["blockers"]))

    def test_preview_apply_idempotence_and_failed_write_protection(self):
        item = self.item("sitrus-berry")
        snapshot = make_snapshot({"sitrusberry": entry(item, de_name="Tsitrubeere",
                                                       de_desc="Heilt KP.")})
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            catalog = path / "items.json"
            original = json.dumps([item])
            catalog.write_text(original)
            (path / "regulations.json").write_text(json.dumps(self.regulations))
            kw = dict(data_directory=path, cache_directory=path / "cache")
            import_items(snapshot, **kw)
            self.assertEqual(catalog.read_text(), original)
            _, applied, report = import_items(snapshot, apply=True, **kw)
            self.assertFalse(report["blockers"])
            self.assertEqual(json.loads(catalog.read_text()), applied)
            self.assertEqual((path / "cache/items.json.before-step3b").read_text(), original)
            _, reapplied, report = import_items(snapshot, apply=True, **kw)
            self.assertEqual(applied, reapplied)
            self.assertEqual(report["changed_items"], 0)
            bad = make_snapshot({"sitrusberry": entry(item, short_desc="Cures poison.")})
            old_text = catalog.read_text()
            with self.assertRaises(ValueError):
                import_items(bad, apply=True, **kw)
            self.assertEqual(catalog.read_text(), old_text)


if __name__ == "__main__":
    unittest.main()
