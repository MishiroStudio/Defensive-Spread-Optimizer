"""Offline regression tests for format discovery and synchronized item legality."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from tools.import_regulations import import_regulations, flatten_forms
from tools.import_regulations_showdown import format_groups, migrate_catalog, map_pokemon
from tools.showdown_data import regulation_sources

ROOT = Path(__file__).resolve().parents[1]
SHA = "8d01c971dc3896917e331e34fa43fe266fc71f93"
FUTURE = "a" * 40


def form(number, name, dex=None):
    return {"pokemon_id": number, "api_name": name, "name_en": name.title(),
            "name_de": name.title(), "national_dex": dex or number, "is_default": True}


def species(name, number, legal=True):
    return {"id": name, "num": number, "legal": legal, "base_species_id": name}


def item(name, number, legal=True):
    return {"id": name, "num": number, "legal": legal}


def fmt(code, mod, pok, items, *, bo3=False, year=2026):
    return {"id": f"gen9championsvgc{year}reg{code.lower().replace('-', '')}" + ("bo3" if bo3 else ""),
            "name": f"[Gen 9 Champions] VGC {year} Reg {code}" + (" (Bo3)" if bo3 else ""),
            "mod": mod, "year": year, "code": code, "is_bo3": bo3,
            "pokemon": pok, "items": items}


def snapshot(formats, active=None, commit=SHA):
    sample = {"data": {}, "text": {"en": {}, "de_status": {}}}
    return {"schema_version": 1, "mod": "champions", "commit": commit,
            "tables": {key: {"sample": sample} for key in ("Pokedex", "Items", "Moves", "Abilities")},
            **{key: {"fixture": 1} for key in ("learnsets", "type_chart", "natures", "names", "format_candidates")},
            "regulation_sources": {"current_format_id": active or formats[0]["id"], "formats": formats}}


def old_reg(code, local_ids, *, current=False, mod="champions"):
    return {"id": "reg-" + code.lower(), "name": "Regulation " + code, "code": code, "year": 2026,
            "format_name": f"[Gen 9 Champions] VGC 2026 Reg {code}", "mod": mod,
            "status": "current" if current else "expired", "pokemon_ids": local_ids, "showdown_commit": "b" * 40}


def fixture():
    forms = [form(1, "alpha"), form(2, "beta"), form(3, "gamma")]
    # Use genuine, fully schema-valid catalog records for apply tests; the
    # mock mod pool refers to their real Showdown identities and numbers.
    catalog = json.loads((ROOT / "data/items.json").read_text())
    items = [deepcopy(next(i for i in catalog if i["showdown_id"] == name))
             for name in ("sitrusberry", "lifeorb")]
    for value in items:
        value["legal_in_regulations"] = ["reg-m-a", "reg-m-b"]
    existing = {"schema_version": 2, "source": {"commit": "b" * 40}, "current_regulation_id": "reg-m-b",
                "regulations": [old_reg("M-B", [1], current=True), old_reg("M-A", [2], mod="championsregma")]}
    first = fmt("M-E", "champions", [species("alpha", 1), species("gamma", 3)],
                [item(i["showdown_id"], i["showdown_num"]) for i in items])
    duplicate = deepcopy(first)
    duplicate["id"] += "bo3"
    duplicate["name"] += " (Bo3)"
    duplicate["is_bo3"] = True
    second = fmt("M-B", "championsregmb", [species("alpha", 1)],
                 [item(items[0]["showdown_id"], items[0]["showdown_num"])])
    return forms, items, existing, snapshot([first, duplicate, second])


class RegulationMigrationTests(unittest.TestCase):
    def test_new_regulation_deduplicates_bo3_preserves_archive_and_updates_items(self):
        forms, items, old, source = fixture()
        original = deepcopy((forms, items, old))
        updated, new_items, report = migrate_catalog(forms, items, old, source)
        self.assertFalse(report["blockers"])
        self.assertEqual(updated["current_regulation_id"], "reg-m-e")
        self.assertEqual(report["new_regulations"], ["reg-m-e"])
        self.assertEqual(report["archived_regulations_preserved"], ["reg-m-a"])
        self.assertEqual(report["discovered_formats"], 3)
        self.assertEqual(report["discovered_regulations"], 2)
        by_id = {r["id"]: r for r in updated["regulations"]}
        self.assertEqual(by_id["reg-m-a"], original[2]["regulations"][1])
        self.assertEqual(by_id["reg-m-b"]["pokemon_ids"], [1])
        self.assertEqual(by_id["reg-m-e"]["pokemon_ids"], [1, 3])
        self.assertNotIn("reg-m-b", new_items[1]["legal_in_regulations"])
        self.assertIn("reg-m-a", new_items[1]["legal_in_regulations"])
        self.assertIn("reg-m-e", new_items[1]["legal_in_regulations"])
        self.assertEqual(new_items[1]["mechanics"], items[1]["mechanics"])
        self.assertEqual((forms, items, old), original)
        self.assertTrue(report["learnsets_need_refresh"])
        self.assertEqual(report["new_champions_forms"], ["gamma"])

    def test_returning_regulation_uses_alias_not_alphabetical_or_mod(self):
        forms, items, old, source = fixture()
        first, first_items, _ = migrate_catalog(forms, items, old, source)
        source["regulation_sources"]["current_format_id"] = source["regulation_sources"]["formats"][2]["id"]
        output, _, report = migrate_catalog(forms, first_items, first, source)
        self.assertFalse(report["blockers"])
        self.assertEqual(output["current_regulation_id"], "reg-m-b")

    def test_both_bo3_and_standard_must_agree(self):
        _, _, _, source = fixture()
        source["regulation_sources"]["formats"][1]["pokemon"][1]["legal"] = False
        with self.assertRaisesRegex(ValueError, "standard/Bo3 legality differs"):
            format_groups(regulation_sources(source))

    def test_older_format_sharing_live_mod_is_preserved(self):
        forms, items, old, source = fixture()
        source["regulation_sources"]["formats"][2]["mod"] = "champions"
        output, updated, report = migrate_catalog(forms, items, old, source)
        self.assertFalse(report["blockers"])
        self.assertIn("reg-m-b", report["archived_regulations_preserved"])
        self.assertIn("reg-m-b", updated[1]["legal_in_regulations"])
        historical = next(r for r in output["regulations"] if r["id"] == "reg-m-b")
        self.assertEqual(historical["showdown_commit"], "b" * 40)
        self.assertEqual(historical["status"], "expired")

    def test_upcoming_shared_live_mod_waits_for_alias(self):
        forms, items, old, source = fixture()
        source["regulation_sources"]["current_format_id"] = source["regulation_sources"]["formats"][2]["id"]
        output, _, report = migrate_catalog(forms, items, old, source)
        self.assertFalse(report["blockers"])
        self.assertEqual(report["deferred_regulations_without_independent_pool"], ["reg-m-e"])
        self.assertNotIn("reg-m-e", {r["id"] for r in output["regulations"]})

    def test_missing_legal_forms_and_items_block_instead_of_silent_drop(self):
        forms, items, old, source = fixture()
        for f in source["regulation_sources"]["formats"][:2]:
            f["pokemon"].append(species("newform", 100))
            f["items"].append(item("newstone", 999))
        _, _, report = migrate_catalog(forms, items, old, source)
        self.assertTrue(any("newform" in message for message in report["blockers"]))
        self.assertTrue(any("newstone" in message for message in report["blockers"]))

    def test_only_exact_known_cosmetic_variants_may_be_collapsed(self):
        forms = [form(869, "alcremie")]
        ids, missing, represented = map_pokemon(forms, [
            species("alcremie", 869), species("alcremiecaramelswirl", 869),
            species("alcremienewmega", 869)])
        self.assertEqual(ids, [869])
        self.assertEqual(missing, ["alcremienewmega"])
        self.assertEqual(represented[0]["local_api_name"], "alcremie")

    def test_legality_uses_matching_dex_number(self):
        ids, missing, _ = map_pokemon([form(1, "alpha")], [species("alpha", 2)])
        self.assertEqual(ids, [])
        self.assertEqual(missing, ["alpha"])

    def test_old_snapshot_rejected_and_alias_checked(self):
        _, _, _, source = fixture()
        source["regulation_sources"]["current_format_id"] = "unknown"
        with self.assertRaisesRegex(ValueError, "vgc alias"):
            regulation_sources(source)
        del source["regulation_sources"]
        with self.assertRaisesRegex(ValueError, "lacks regulation_sources"):
            regulation_sources(source)

    def test_apply_preview_backup_and_repeat(self):
        forms, items, old, source = fixture()
        with tempfile.TemporaryDirectory() as directory:
            data, cache = Path(directory) / "data", Path(directory) / "cache"
            data.mkdir()
            values = {"pokemon_v2": [{"dex": f["national_dex"], "forms": [f]} for f in forms],
                      "items": items, "regulations": old}
            paths = {key: data / f"{key}.json" for key in values}
            for key, path in paths.items():
                path.write_text(json.dumps(values[key]), encoding="utf-8")
            before = {key: path.read_bytes() for key, path in paths.items()}
            import_regulations(source, data_directory=data, cache_directory=cache)
            self.assertEqual(before, {key: path.read_bytes() for key, path in paths.items()})
            import_regulations(source, data_directory=data, cache_directory=cache, apply=True)
            after = {key: path.read_bytes() for key, path in paths.items()}
            self.assertNotEqual(before["regulations"], after["regulations"])
            self.assertNotEqual(before["items"], after["items"])
            self.assertEqual(before["pokemon_v2"], after["pokemon_v2"])
            for key in ("regulations", "items"):
                self.assertEqual((cache / f"{key}.json.before-step4").read_bytes(), before[key])
            import_regulations(source, data_directory=data, cache_directory=cache, apply=True)
            self.assertEqual(after, {key: path.read_bytes() for key, path in paths.items()})
            for f in source["regulation_sources"]["formats"][:2]:
                f["pokemon"].append(species("missing", 99))
            with self.assertRaises(ValueError):
                import_regulations(source, data_directory=data, cache_directory=cache, apply=True)
            self.assertEqual(after, {key: path.read_bytes() for key, path in paths.items()})


class ProductionRegulationTests(unittest.TestCase):
    def test_production_membership_is_valid(self):
        data = json.loads((ROOT / "data/regulations.json").read_text())
        items = json.loads((ROOT / "data/items.json").read_text())
        forms = flatten_forms(json.loads((ROOT / "data/pokemon_v2.json").read_text()))
        by_id = {r["id"]: r for r in data["regulations"]}
        known = {form["pokemon_id"] for form in forms}
        self.assertEqual(len(by_id), len(data["regulations"]))
        self.assertEqual([r["id"] for r in data["regulations"] if r["status"] == "current"],
                         [data["current_regulation_id"]])
        for record in data["regulations"]:
            self.assertTrue(set(record["pokemon_ids"]) <= known)
            self.assertTrue(any(record["id"] in item["legal_in_regulations"] for item in items))
        for value in items:
            self.assertTrue(set(value["legal_in_regulations"]) <= by_id.keys())

    def test_audited_baseline_reg_m_b_stones_not_legal(self):
        data = json.loads((ROOT / "data/regulations.json").read_text())
        mb = next(r for r in data["regulations"] if r["id"] == "reg-m-b")
        if mb.get("showdown_commit") != SHA or "format_id" not in mb:
            self.skipTest("Different snapshot/legacy data")
        items = json.loads((ROOT / "data/items.json").read_text())
        by_key = {i["showdown_id"]: i for i in items}
        for key in ("heatranite", "latiasite", "latiosite", "tatsugirinite"):
            self.assertNotIn("reg-m-b", by_key[key]["legal_in_regulations"])


if __name__ == "__main__":
    unittest.main()
