"""Offline regression tests for resolved Showdown learnsets and regulation scope."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from tools.import_learnset import import_learnsets, load_pokemon_forms
from tools.import_learnset_showdown import migrate_catalog, regulation_scope
from tools.showdown_data import LEARNSET_SOURCE_MODS, resolved_learnset_sources

ROOT = Path(__file__).resolve().parents[1]
SHA = "8d01c971dc3896917e331e34fa43fe266fc71f93"
FUTURE = "a" * 40


def form(number, name):
    return {"pokemon_id": number, "api_name": name, "name_en": name.title(), "name_de": name.title(),
            "national_dex": number, "is_default": True, "types": ["normal"],
            "base_stats": {stat: 50 for stat in ("hp", "atk", "def", "spa", "spd", "spe")}, "abilities": []}


def pool(number, name, *moves):
    return {"showdown_id": name, "national_dex": number, "learnset_source_id": name,
            "types": ["normal"], "base_stats": form(number, name)["base_stats"], "abilities": [],
            "moves": [{"move_id": i, "api_name": n} for i, n in moves]}


def reference(number, name, *, active=True, commit=SHA):
    return {"move_id": number, "api_name": name,
            "values_source": "champions" if active else "scarlet-violet",
            "source": {"mod": "champions" if active else "gen9", "commit": commit}}


def raw_move(number, *, active=True):
    return {"data": {"num": number, "isNonstandard": None if active else "Past"},
            "text": {"en": {}, "de_status": {}}}


def snapshot(commit=SHA):
    placeholder = {"data": {}, "text": {"en": {}, "de_status": {}}}
    latest = [
        pool(1, "alpha", (1, "pound")),
        pool(2, "beta", (1, "pound"), (2, "karatechop")),
    ]
    fallbacks = [
        pool(1, "alpha", (3, "doubleslap")),
        pool(2, "beta", (3, "doubleslap")),
        pool(3, "gamma", (3, "doubleslap")),
    ]
    sources = {
        key: {"key": key, "mod": mod, "generation": gen,
              "entries": deepcopy(latest if key == "champions" else fallbacks)}
        for key, (mod, gen) in LEARNSET_SOURCE_MODS.items()
    }
    return {"schema_version": 1, "mod": "champions", "commit": commit,
            "tables": {**{k: {"sample": placeholder} for k in ("Pokedex", "Items", "Abilities")},
                       "Moves": {"pound": raw_move(1), "karatechop": raw_move(2),
                                 "doubleslap": raw_move(3, active=False)}},
            "learnset_sources": sources,
            **{k: {"fixture": 1} for k in ("learnsets", "type_chart", "natures", "names", "format_candidates")}}


def regs():
    return {"current_regulation_id": "reg-m-d",
            "regulations": [{"id": "reg-m-d", "mod": "champions", "pokemon_ids": [1]},
                            {"id": "reg-m-a", "mod": "championsregma", "pokemon_ids": [2]}]}


def fixtures():
    forms = [form(1, "alpha"), form(2, "beta"), form(3, "gamma")]
    moves = [reference(1, "pound"), reference(2, "karatechop"), reference(3, "doubleslap", active=False)]
    previous = [
        {"pokemon_id": 1, "learnset_source": "champions", "move_ids": [1]},
        {"pokemon_id": 2, "learnset_source": "scarlet-violet", "move_ids": [3]},
        {"pokemon_id": 3, "learnset_source": "scarlet-violet", "move_ids": [3]},
    ]
    return forms, moves, regs(), previous, snapshot()


class LearnsetMigrationTests(unittest.TestCase):
    def test_historical_only_form_uses_current_champions_movepool(self):
        forms, moves, regulations, previous, source = fixtures()
        unchanged = deepcopy(regulations)
        records, report = migrate_catalog(forms, moves, regulations, previous, source)
        by_id = {r["pokemon_id"]: r for r in records}
        self.assertEqual(by_id[1]["move_ids"], [1])
        self.assertEqual(by_id[2]["move_ids"], [1, 2])
        self.assertEqual(by_id[2]["learnset_source"], "champions")
        self.assertTrue(by_id[2]["available_in_champions"])
        self.assertFalse(by_id[2]["is_fallback"])
        self.assertEqual(by_id[2]["source"]["commit"], SHA)
        self.assertEqual(by_id[2]["source"]["mod"], "champions")
        self.assertEqual(by_id[3]["move_ids"], [3])
        self.assertTrue(by_id[3]["is_fallback"])
        self.assertEqual(regulations, unchanged)
        self.assertEqual(report["historical_only_champions_forms"], 1)
        self.assertEqual(report["changed_movepools"], 1)

    def test_returning_older_regulation_does_not_change_movepools(self):
        forms, moves, regulations, previous, source = fixtures()
        initial, _ = migrate_catalog(forms, moves, regulations, previous, source)
        regulations["current_regulation_id"] = "reg-m-a"
        rotated, _ = migrate_catalog(forms, moves, regulations, previous, source)
        self.assertEqual(rotated, initial)

    def test_champions_missing_pool_must_not_fall_back(self):
        forms, moves, regulations, previous, source = fixtures()
        source["learnset_sources"]["champions"]["entries"].pop()
        with self.assertRaisesRegex(ValueError, "no current Champions learnset"):
            migrate_catalog(forms, moves, regulations, previous, source)

    def test_catalog_commit_mismatch_requires_current_move_import(self):
        forms, moves, regulations, previous, source = fixtures()
        source["commit"] = FUTURE
        with self.assertRaisesRegex(ValueError, "Run tools/import_moves.py"):
            migrate_catalog(forms, moves, regulations, previous, source)

    def test_non_champions_move_cannot_enter_champions_pool(self):
        forms, moves, regulations, previous, source = fixtures()
        source["learnset_sources"]["champions"]["entries"][0]["moves"] = [{"move_id": 3, "api_name": "doubleslap"}]
        with self.assertRaisesRegex(ValueError, "non-Champions move IDs"):
            migrate_catalog(forms, moves, regulations, previous, source)

    def test_move_number_slug_mismatch_blocks(self):
        forms, moves, regulations, previous, source = fixtures()
        source["learnset_sources"]["champions"]["entries"][0]["moves"] = [{"move_id": 1, "api_name": "different"}]
        with self.assertRaisesRegex(ValueError, "Move ID 1"):
            migrate_catalog(forms, moves, regulations, previous, source)

    def test_old_raw_snapshot_is_rejected_for_learnsets(self):
        forms, moves, regulations, previous, source = fixtures()
        del source["learnset_sources"]
        with self.assertRaisesRegex(ValueError, "resolved learnset_sources"):
            migrate_catalog(forms, moves, regulations, previous, source)

    def test_duplicate_or_unknown_regulation_pokemon_id_blocks(self):
        forms, _, regulations, _, _ = fixtures()
        regulations["regulations"][1]["pokemon_ids"] = [999]
        with self.assertRaisesRegex(ValueError, "missing Pokémon IDs"):
            regulation_scope(regulations, forms)
        regulations["regulations"][1]["pokemon_ids"] = [2, 2]
        with self.assertRaisesRegex(ValueError, "Invalid/duplicate"):
            regulation_scope(regulations, forms)

    def test_resolved_snapshot_validates_duplicates_and_missing_mod(self):
        source = snapshot()
        self.assertEqual(len(resolved_learnset_sources(source)["champions"]), 2)
        source["learnset_sources"]["champions"]["entries"].append(
            source["learnset_sources"]["champions"]["entries"][0])
        with self.assertRaisesRegex(ValueError, "duplicate learnset"):
            resolved_learnset_sources(source)
        source = snapshot()
        del source["learnset_sources"]["bdsp"]
        with self.assertRaisesRegex(ValueError, "complete resolved"):
            resolved_learnset_sources(source)

    def test_preview_apply_and_repeated_apply_preserve_regulations(self):
        forms, moves, regulations, previous, source = fixtures()
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory) / "data"
            cache = Path(directory) / "cache"
            data.mkdir()
            values = {"pokemon_v2": [{"dex": f["national_dex"], "forms": [f]} for f in forms],
                      "moves": moves, "regulations": regulations, "learnsets": previous}
            for key, value in values.items():
                (data / f"{key}.json").write_text(json.dumps(value), encoding="utf-8")
            paths = {key: data / f"{key}.json" for key in values}
            before = {key: path.read_bytes() for key, path in paths.items()}
            preview, _ = import_learnsets(source, data_directory=data, cache_directory=cache)
            self.assertEqual({key: path.read_bytes() for key, path in paths.items()}, before)
            self.assertEqual(json.loads((cache / "learnsets_preview.json").read_text()), preview)
            import_learnsets(source, data_directory=data, cache_directory=cache, apply=True)
            after = paths["learnsets"].read_bytes()
            self.assertNotEqual(after, before["learnsets"])
            self.assertEqual((cache / "learnsets.json.before-step3e").read_bytes(), before["learnsets"])
            import_learnsets(source, data_directory=data, cache_directory=cache, apply=True)
            self.assertEqual(paths["learnsets"].read_bytes(), after)
            for key in ("pokemon_v2", "moves", "regulations"):
                self.assertEqual(paths[key].read_bytes(), before[key])
            del source["learnset_sources"]
            with self.assertRaises(ValueError):
                import_learnsets(source, data_directory=data, cache_directory=cache, apply=True)
            self.assertEqual(paths["learnsets"].read_bytes(), after)
            self.assertTrue(json.loads((cache / "learnsets_import_report.json").read_text())["blockers"])


class ProductionLearnsetTests(unittest.TestCase):
    def test_all_forms_current_and_historical_covered_and_links_valid(self):
        forms = load_pokemon_forms(ROOT / "data/pokemon_v2.json")
        moves = json.loads((ROOT / "data/moves.json").read_text())
        regs_data = json.loads((ROOT / "data/regulations.json").read_text())
        sets = json.loads((ROOT / "data/learnsets.json").read_text())
        _, _, union, _ = regulation_scope(regs_data, forms)
        self.assertEqual(len(sets), len(forms))
        self.assertEqual({e["pokemon_id"] for e in sets}, {f["pokemon_id"] for f in forms})
        self.assertEqual({e["pokemon_id"] for e in sets if e["learnset_source"] == "champions"}, union)
        ids = {m["move_id"] for m in moves}
        for entry in sets:
            self.assertEqual(entry["move_ids"], sorted(set(entry["move_ids"])))
            self.assertTrue(set(entry["move_ids"]) <= ids)

    def test_known_baseline_removed_moves_do_not_reappear(self):
        moves = json.loads((ROOT / "data/moves.json").read_text())
        sets = json.loads((ROOT / "data/learnsets.json").read_text())
        ids = {m["api_name"]: m["move_id"] for m in moves}
        by_name = {r["api_name"]: r for r in sets}
        if by_name["sirfetchd"].get("source", {}).get("commit") != SHA:
            self.skipTest("Different snapshot; baseline balance assertions no longer apply")
        for record in sets:
            if record["learnset_source"] == "champions":
                self.assertNotIn(ids["terablast"], record["move_ids"])
        self.assertIn(ids["meteorassault"], by_name["sirfetchd"]["move_ids"])
        self.assertNotIn(ids["mirrorcoat"], by_name["archaludon"]["move_ids"])


if __name__ == "__main__":
    unittest.main()
