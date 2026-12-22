"""Offline regression tests for step 3d and the production move catalog."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from tools.import_moves import import_moves, validate_moves
from tools.import_moves_showdown import current_move, migrate_catalog

ROOT = Path(__file__).resolve().parents[1]
BASELINE = "8d01c971dc3896917e331e34fa43fe266fc71f93"
FUTURE = "a" * 40


def entry(name="Test Move", number=999, *, summary="No additional effect.",
          german_name="Testattacke", german_summary=None, **raw):
    return {
        "data": {"name": name, "num": number, "type": "Fire", "category": "Special",
                 "basePower": 50, "accuracy": 100, "pp": 15, "priority": 0,
                 "target": "normal", "flags": {"protect": 1, "contact": 0}, **raw},
        "omitted_callbacks": [],
        "text": {"en": {"name": name, "shortDesc": summary, "desc": summary},
                 "de": {"name": german_name, "shortDesc": german_summary or summary,
                        "desc": german_summary or summary},
                 "de_status": {"name": "showdown_de", "shortDesc": "showdown_de" if german_summary else "english_fallback",
                               "desc": "showdown_de" if german_summary else "english_fallback"}},
    }


def snapshot(table, commit=BASELINE):
    return {"schema_version": 1, "mod": "champions", "commit": commit,
            "tables": {**{k: {"sample": entry()} for k in ("Pokedex", "Items", "Abilities")}, "Moves": table},
            **{k: {"fixture": 1} for k in ("learnsets", "type_chart", "natures", "names", "format_candidates")}}


def record(key="testmove", number=999, **kwargs):
    return current_move({}, key, entry(number=number, **kwargs), BASELINE)


def learnsets(*ids):
    return [{"pokemon_id": 1, "move_ids": list(ids)}]


class MoveMigrationTests(unittest.TestCase):
    def test_structured_values_and_pp_preserve_other_games(self):
        old = record()
        old["pp_by_source"]["scarlet-violet"] = 20
        new = entry(accuracy=True, basePower=0, pp=5, priority=1, category="Status",
                    target="allAdjacentFoes", flags={"protect": 1, "sound": 1},
                    secondaries=[{"chance": 20, "volatileStatus": "flinch"},
                                 {"self": {"boosts": {"atk": 1}}}],
                    drain=[1, 2], multihit=[2, 5], multiaccuracy=True)
        new["omitted_callbacks"] = ["basePowerCallback", "secondaries.1.onHit", "condition.onStart"]
        result, report = migrate_catalog([old], learnsets(999), snapshot({"testmove": new}, FUTURE))
        self.assertFalse(report["blockers"])
        move = result[0]
        self.assertEqual((move["move_id"], move["api_name"]), (999, "testmove"))
        self.assertEqual(move["pp_by_source"], {"champions": 8, "scarlet-violet": 20})
        self.assertEqual(move["max_pp"], 8)
        self.assertTrue(move["always_hits"])
        self.assertIsNone(move["accuracy"])
        self.assertIsNone(move["power"])
        self.assertTrue(move["is_spread_move"])
        self.assertEqual(move["properties"], ["protect", "sound"])
        effects = move["effects"]
        self.assertEqual(effects["secondary_effects"][0]["chance"], 20)
        self.assertTrue(effects["secondary_effects"][1]["has_custom_logic"])
        self.assertEqual(effects["secondary_effects"][1]["self_stat_changes"], {"atk": 1})
        self.assertEqual(effects["callback_fields"], ["basePowerCallback"])
        self.assertTrue(effects["dynamic_power"])
        self.assertEqual(effects["drain"], [1, 2])

    def test_german_source_priority_and_invalidate_old_effect_on_change(self):
        old = record(summary="Previous unfamiliar effect.", german_summary="Alter Effekt.")
        new = entry(summary="New unfamiliar effect.")
        result, report = migrate_catalog([old], learnsets(999), snapshot({"testmove": new}, FUTURE))
        self.assertEqual(result[0]["effects"]["summary_de"], "New unfamiliar effect.")
        self.assertTrue(result[0]["effects"]["summary_de_is_fallback"])
        self.assertEqual(report["german_summary_fallbacks"], ["testmove"])
        new = entry(summary="New unfamiliar effect.", german_summary="Neuer Effekt.")
        result, _ = migrate_catalog(result, learnsets(999), snapshot({"testmove": new}, FUTURE))
        self.assertEqual(result[0]["effects"]["summary_de"], "Neuer Effekt.")
        self.assertEqual(result[0]["source"]["summary_de_source"], "showdown_de")

    def test_old_move_values_and_effects_are_not_overwritten_with_wrong_mod(self):
        old = record()
        old.update(values_source="sword-shield", pp_by_source={"sword-shield": 15})
        old["source"].update(mod="gen8", commit="b" * 40)
        current = entry(isNonstandard="Past", basePower=150, pp=5, german_name="Neuer Name",
                        summary="Different effect.")
        result, report = migrate_catalog([old], learnsets(999), snapshot({"testmove": current}))
        self.assertFalse(report["blockers"])
        self.assertEqual(result[0]["power"], 50)
        self.assertEqual(result[0]["effects"], old["effects"])
        self.assertEqual(result[0]["source"]["mod"], "gen8")
        self.assertEqual(result[0]["name_de"], "Neuer Name")

    def test_new_standard_move_only_and_id_collision(self):
        old = record()
        table = {"testmove": entry(), "newmove": entry("New Move", 998),
                 "pastmove": entry("Past Move", 997, isNonstandard="Past"),
                 "capmove": entry("CAP", 996, isNonstandard="CAP"),
                 "collision": entry("Collision", 999)}
        result, report = migrate_catalog([old], learnsets(999), snapshot(table))
        self.assertEqual([m["api_name"] for m in result], ["newmove", "testmove"])
        self.assertEqual(report["new_moves"], ["newmove"])
        self.assertIn("collides", report["blockers"][0])

    def test_retired_current_move_and_missing_learnset_ids_block_apply(self):
        old = record()
        result, report = migrate_catalog([old], learnsets(999, 987), snapshot({"testmove": entry(isNonstandard="Past")}))
        self.assertEqual(result[0]["move_id"], 999)
        self.assertTrue(any("no longer available" in item for item in report["blockers"]))
        self.assertTrue(any("987" in item for item in report["blockers"]))

    def test_number_mismatch_blocks(self):
        _, report = migrate_catalog([record()], learnsets(999), snapshot({"testmove": entry(number=998)}))
        self.assertTrue(any("stable ID" in item for item in report["blockers"]))

    def test_preview_apply_backup_and_repeat(self):
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory) / "data"
            cache = Path(directory) / "cache"
            data.mkdir()
            moves = data / "moves.json"
            sets = data / "learnsets.json"
            moves.write_text(json.dumps([record()]))
            sets.write_text(json.dumps(learnsets(999)))
            before, sets_before = moves.read_bytes(), sets.read_bytes()
            source = snapshot({"testmove": entry(basePower=70)}, FUTURE)
            result, _ = import_moves(source, data_directory=data, cache_directory=cache)
            self.assertEqual(moves.read_bytes(), before)
            self.assertEqual(json.loads((cache / "moves_preview.json").read_text()), result)
            import_moves(source, data_directory=data, cache_directory=cache, apply=True)
            after = moves.read_bytes()
            self.assertNotEqual(before, after)
            self.assertEqual((cache / "moves.json.before-step3d").read_bytes(), before)
            import_moves(source, data_directory=data, cache_directory=cache, apply=True)
            self.assertEqual(moves.read_bytes(), after)
            self.assertEqual(sets.read_bytes(), sets_before)
            with self.assertRaises(ValueError):
                import_moves(snapshot({"testmove": entry(number=998)}),
                             data_directory=data, cache_directory=cache, apply=True)
            self.assertEqual(moves.read_bytes(), after)

    def test_fling_remains_item_driven(self):
        fling = current_move({}, "fling", entry("Fling", 374, basePower=0), BASELINE)
        self.assertEqual(fling["effects"]["dynamic_power_source"], "attacker_item.fling_power")
        self.assertTrue(fling["effects"]["dynamic_power"])


class ProductionMoveCatalogTests(unittest.TestCase):
    def test_production_catalog_and_learnset_references(self):
        moves = json.loads((ROOT / "data/moves.json").read_text())
        sets = json.loads((ROOT / "data/learnsets.json").read_text())
        validate_moves(moves)
        ids = {move["move_id"] for move in moves}
        self.assertTrue(all(set(record["move_ids"]) <= ids for record in sets))
        # Pin the five confirmed balance changes only for the audited snapshot,
        # not for future regulation updates with legitimate balance changes.
        by_name = {move["api_name"]: move for move in moves}
        if by_name["rockslide"]["source"].get("commit") == BASELINE:
            for name in ("rockslide", "ironhead"):
                effects = by_name[name]["effects"]
                self.assertEqual(effects["secondary_effects"][0]["chance"], 20)
                self.assertIn("20%", effects["summary_de"])
            self.assertEqual(by_name["freezedry"]["effects"]["secondary_effects"], [])
            self.assertNotIn("einfrieren", by_name["freezedry"]["effects"]["summary_de"])
            self.assertIn("1/16", by_name["saltcure"]["effects"]["summary_de"])
            self.assertIn("Wechsel", by_name["ragefist"]["effects"]["summary_de"])


if __name__ == "__main__":
    unittest.main()
