"""Offline regression tests for ability migration and stable references."""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from tools.import_abilities import import_abilities
from tools.import_abilities_showdown import (
    BASELINE_COMMIT, ASPECTS, migrate_catalog, pokemon_references, validate_catalog,
)

ROOT = Path(__file__).resolve().parents[1]
FUTURE = "a" * 40


def ability(name="Test Ability", num=10, *, en="Grants immunity.", de_name="Testfähigkeit",
            de_desc=None, german_name_status="showdown_de", nonstandard=None):
    return {"data": {"name": name, "num": num, "isNonstandard": nonstandard, "flags": {}},
            "omitted_callbacks": ["onTryHit"],
            "text": {"en": {"name": name, "desc": en, "shortDesc": en},
                     "de": {"name": de_name, "desc": de_desc or en, "shortDesc": de_desc or en},
                     "de_status": {"name": german_name_status,
                                   "desc": "showdown_de" if de_desc else "english_fallback",
                                   "shortDesc": "showdown_de" if de_desc else "english_fallback"}}}


def snapshot(table, commit=BASELINE_COMMIT):
    sample = ability()
    return {"schema_version": 1, "mod": "champions", "commit": commit,
            "tables": {**{k: {"sample": sample} for k in ("Pokedex", "Items", "Moves")}, "Abilities": table},
            **{k: {"test": 1} for k in ("learnsets", "type_chart", "natures", "names", "format_candidates")}}


def record(api_name="test-ability", number=400, en_name="Test Ability", de_name="Alte Fähigkeit"):
    return {"ability_id": number, "api_name": api_name, "name_en": en_name, "name_de": de_name,
            "description_en": "Legacy effect.", "description_de": "Deutsch aus dem Bestand."}


def pokemon(*names):
    return [{"dex": 1, "forms": [{"api_name": "sample", "pokemon_id": 1, "base_stats": {"hp": 1},
                                "abilities": [{"api_name": name, "name_en": name, "name_de": name,
                                               "is_hidden": i == 1, "slot": i + 1}
                                              for i, name in enumerate(names)]}]}]


class AbilityMigrationTests(unittest.TestCase):
    def test_showdown_priority_and_identity(self):
        old = record()
        pok = pokemon("test-ability")
        original = deepcopy(pok)
        result, updated, report = migrate_catalog([old], pok, snapshot({
            "testability": ability(de_desc="Gewährt Immunität.")}))
        self.assertFalse(report["blockers"])
        item = result[0]
        self.assertEqual((item["ability_id"], item["showdown_num"]), (400, 10))
        self.assertEqual(item["description_en"], "Grants immunity.")
        self.assertEqual(item["description_de"], "Gewährt Immunität.")
        self.assertEqual(item["source"]["field_sources"]["description_de"], "showdown_de")
        reference = updated[0]["forms"][0]["abilities"][0]
        self.assertEqual(reference["name_de"], "Testfähigkeit")
        for field in ("api_name", "slot", "is_hidden"):
            self.assertEqual(reference[field], original[0]["forms"][0]["abilities"][0][field])
        self.assertEqual(pok, original)

    def test_english_fallback_not_false_german_and_future_change(self):
        old = record()
        first, pok, _ = migrate_catalog([old], pokemon("test-ability"), snapshot({
            "testability": ability(de_name="Test Ability", german_name_status="english_fallback")}))
        self.assertEqual(first[0]["description_de"], old["description_de"])
        self.assertEqual(first[0]["source"]["field_sources"]["description_de"], "existing_catalog_de")
        new, _, report = migrate_catalog(first, pok, snapshot({"testability": ability(
            en="Different effect.", de_name="Test Ability", german_name_status="english_fallback")}, FUTURE))
        self.assertFalse(report["blockers"])
        self.assertEqual(new[0]["description_de"], "Different effect.")
        self.assertTrue(new[0]["description_de_is_fallback"])
        self.assertEqual(report["description_de_english_fallbacks"], ["test-ability"])

    def test_known_german_name_exception_and_future_correction(self):
        old = record("own-tempo", 20, "Own Tempo", "Gleichmut")
        first, pok, _ = migrate_catalog([old], pokemon("own-tempo"), snapshot({
            "owntempo": ability("Own Tempo", 20, de_name="Tempomacher")}))
        self.assertEqual(first[0]["name_de"], "Gleichmut")
        second, _, _ = migrate_catalog(first, pok, snapshot({
            "owntempo": ability("Own Tempo", 20, de_name="Gleichmut")}, FUTURE))
        self.assertEqual(second[0]["source"]["field_sources"]["name_de"], "showdown_de")

    def test_run_away_generic_text_does_not_override_reviewed_champions_effect(self):
        old = record("run-away", 50, "Run Away", "Angsthase")
        entry = ability("Run Away", 50, en="No competitive use.", de_name="Angsthase")
        entry["omitted_callbacks"] = ["onTrapPokemon", "onMaybeTrapPokemon"]
        first, pok, _ = migrate_catalog([old], pokemon("run-away"), snapshot({"runaway": entry}))
        self.assertIn("switching out", first[0]["description_en"])
        self.assertEqual(first[0]["source"]["field_sources"]["description_en"], "reviewed_champions_override")
        # No longer make the claim if the basis for the exception disappears.
        entry["omitted_callbacks"] = []
        next_records, _, _ = migrate_catalog(first, pok, snapshot({"runaway": entry}, FUTURE))
        self.assertEqual(next_records[0]["description_en"], "No competitive use.")
        self.assertTrue(next_records[0]["description_de_is_fallback"])
        self.assertEqual(next_records[0]["description_de"], "No competitive use.")

    def test_new_referenced_ability_and_collision_protection(self):
        old = record()
        pok = pokemon("test-ability", "special-order")
        table = {"testability": ability(), "specialorder": ability("Special Order", 320,
                    en="On switch-in, this Pokemon's Sp. Atk is raised by 1 stage.",
                    de_name="Special Order", german_name_status="english_fallback")}
        records, updated, report = migrate_catalog([old], pok, snapshot(table))
        self.assertFalse(report["blockers"])
        self.assertEqual(len(records), 2)
        new = next(i for i in records if i["api_name"] == "special-order")
        self.assertEqual(new["ability_id"], 320)
        self.assertTrue(new["name_de_is_fallback"])
        self.assertIn("1 Stufe", new["description_de"])
        self.assertFalse(new["description_de_is_fallback"])
        # Applying a second time must produce byte-equivalent JSON data.
        repeated, repeated_pokemon, report2 = migrate_catalog(records, updated, snapshot(table))
        self.assertEqual(records, repeated)
        self.assertEqual(updated, repeated_pokemon)
        self.assertEqual(report2["changed_records"], 0)
        table["specialorder"]["data"]["num"] = 400
        _, _, collision = migrate_catalog([old], pok, snapshot(table))
        self.assertTrue(collision["blockers"])
        self.assertIn("special-order", collision["unresolved_pokemon_abilities"])

    def test_aggregate_keeps_existing_id_and_four_variants(self):
        old = record("embody-aspect", 303, "Embody Aspect", "Erinnerungskraft")
        table = {}
        for number, (key, (mask, stat, _, _)) in enumerate(ASPECTS.items(), 301):
            table[key] = ability(f"Embody Aspect ({mask})", number,
                en=f"Terastallized {mask} Mask Ogerpon: On switch-in, {stat} is raised by 1 stage.",
                nonstandard="Unobtainable")
        result, _, report = migrate_catalog([old], pokemon("embody-aspect"), snapshot(table))
        self.assertFalse(report["blockers"])
        self.assertEqual(result[0]["ability_id"], 303)
        self.assertEqual(len(result[0]["showdown_variants"]), 4)
        self.assertIn("Brunnenmaske", result[0]["description_de"])
        table["embodyaspectteal"]["text"]["en"]["desc"] = "Changed effect."
        _, _, blocked = migrate_catalog([old], pokemon("embody-aspect"), snapshot(table))
        self.assertTrue(blocked["blockers"])

    def test_preview_apply_and_no_write_on_blocker(self):
        baseline = [record()]
        pok = pokemon("test-ability")
        snap = snapshot({"testability": ability()})
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            af, pf = path / "abilities.json", path / "pokemon_v2.json"
            af.write_text(json.dumps(baseline))
            pf.write_text(json.dumps(pok))
            originals = (af.read_bytes(), pf.read_bytes())
            kwargs = {"data_directory": path, "cache_directory": path / "cache"}
            import_abilities(snap, **kwargs)
            self.assertEqual((af.read_bytes(), pf.read_bytes()), originals)
            import_abilities(snap, apply=True, **kwargs)
            applied = (af.read_bytes(), pf.read_bytes())
            self.assertNotEqual(applied, originals)
            self.assertEqual((path / "cache/abilities.json.before-step3c").read_bytes(), originals[0])
            self.assertEqual((path / "cache/pokemon_v2.json.before-step3c").read_bytes(), originals[1])
            import_abilities(snap, apply=True, **kwargs)
            self.assertEqual((af.read_bytes(), pf.read_bytes()), applied)
            bad = snapshot({"unmapped": ability("Unmapped", 999)})
            with self.assertRaises(ValueError):
                import_abilities(bad, apply=True, **kwargs)
            self.assertEqual((af.read_bytes(), pf.read_bytes()), applied)

    def test_production_catalog_contains_every_reference_and_matching_names(self):
        records = json.loads((ROOT / "data/abilities.json").read_text())
        validate_catalog(records)
        pok = json.loads((ROOT / "data/pokemon_v2.json").read_text())
        by_name = {i["api_name"]: i for i in records}
        for name, refs in pokemon_references(pok).items():
            self.assertIn(name, by_name)
            for ref in refs:
                self.assertEqual(ref["name_en"], by_name[name]["name_en"])
                self.assertEqual(ref["name_de"], by_name[name]["name_de"])
        # Regression checks on known Champions mechanics changes.
        for name, phrase in {"healer": "50 %", "toxic-boost": "verdoppelt",
                             "weak-armor": "2 Stufen", "gale-wings": "volle KP",
                             "protean": "einmal pro Einwechseln",
                             "battle-bond": "einmal pro Kampf", "stalwart": "Delegator",
                             "special-order": "Spezial-Angriff um 1 Stufe"}.items():
            self.assertIn(phrase, by_name[name]["description_de"])


if __name__ == "__main__":
    unittest.main()
