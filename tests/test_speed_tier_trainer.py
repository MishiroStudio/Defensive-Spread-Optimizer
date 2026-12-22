"""Tests for the Speed Tier Trainer model."""

from __future__ import annotations

import random
import unittest

from apps.desktop.tools.speed_tier_trainer.trainer import (
    QuizPokemon,
    QuizSession,
    TrainerCatalog,
    calculate_speed_values,
)


def quiz_pokemon(pokemon_id: int, speed: int) -> QuizPokemon:
    return QuizPokemon(
        pokemon_id=pokemon_id,
        national_dex=pokemon_id,
        api_name=f"pokemon-{pokemon_id}",
        name_de=f"Pokémon {pokemon_id}",
        name_en=f"Pokemon {pokemon_id}",
        base_speed=speed,
        sprite_path=None,
    )


class TrainerCatalogTests(unittest.TestCase):
    def test_shared_data_builds_all_quiz_scopes(self) -> None:
        import json
        from pathlib import Path
        data = json.loads((Path(__file__).resolve().parents[1] / "data" / "regulations.json").read_text(encoding="utf-8"))
        catalog = TrainerCatalog()
        current_id = data["current_regulation_id"]
        by_id = {record["id"]: record for record in data["regulations"]}
        historical = sorted((r for r in by_id.values() if r["id"] != current_id), key=lambda r: (r.get("year", 0), r["code"]), reverse=True)
        expected = [current_id, "all", *(r["id"] for r in historical)]
        self.assertEqual([scope.key for scope in catalog.scopes], expected)
        self.assertEqual([scope.label_de for scope in catalog.scopes], ["Nationaler Dex" if key == "all" else f"Regulation {by_id[key]['code']}" for key in expected])
        national = catalog.entries_for_scope("all")
        known = {p.pokemon_id for p in national}
        self.assertTrue(known)
        for key, record in by_id.items():
            with self.subTest(scope=key):
                entries = catalog.entries_for_scope(key)
                self.assertTrue(entries)
                self.assertEqual({p.pokemon_id for p in entries}, set(record["pokemon_ids"]) & known)
                self.assertTrue(all(1 <= p.base_speed <= 255 for p in entries))

    def test_speed_values_use_champions_minimum_and_maximum_rules(self) -> None:
        values = calculate_speed_values(80)

        self.assertEqual(values.minimum_neutral, 100)
        self.assertEqual(values.minimum_decreased, 90)
        self.assertEqual(values.maximum_neutral, 132)
        self.assertEqual(values.maximum_increased, 145)

    def test_floette_eternal_offers_its_legal_mega_form(self) -> None:
        catalog = TrainerCatalog()
        current = catalog.entries_for_scope("reg-m-c")
        floette = next(
            pokemon
            for pokemon in current
            if pokemon.api_name == "floette-eternal"
        )

        variants = catalog.mega_variants(floette, "reg-m-c")

        self.assertEqual(
            [pokemon.api_name for pokemon in variants],
            ["floette-eternal", "floette-mega"],
        )

    def test_usage_filter_returns_exact_ranked_pool_sizes(self) -> None:
        catalog = TrainerCatalog()
        available = 0
        for scope in catalog.scopes:
            key = scope.key
            with self.subTest(scope=key):
                dataset = catalog.usage_dataset_for_scope(key)
                if dataset is None:
                    # A new regulation may precede the first published monthly table.
                    with self.assertRaisesRegex(ValueError, "No usage data"):
                        catalog.entries_for_scope(key, usage_limit=10)
                    self.assertTrue(catalog.entries_for_scope(key))
                    continue
                available += 1
                eligible = {p.pokemon_id for p in catalog.entries_for_scope(key)}
                expected = [entry.pokemon_id for entry in dataset.entries if entry.pokemon_id in eligible]
                self.assertTrue(expected, f"No eligible ranked Pokémon for {key}")
                for limit in (10, 25, 50, 100):
                    with self.subTest(limit=limit):
                        actual = catalog.entries_for_scope(key, usage_limit=limit)
                        self.assertEqual([p.pokemon_id for p in actual], expected[:limit])
        self.assertGreater(available, 0, "No ranked scope is available at all")

    def test_current_usage_order_is_kept_before_session_shuffle(self) -> None:
        catalog = TrainerCatalog()
        current_id = catalog.scopes[0].key
        dataset = catalog.usage_dataset_for_scope(current_id)
        if dataset is None:
            with self.assertRaisesRegex(ValueError, "No usage data"):
                catalog.entries_for_scope(current_id, usage_limit=10)
            return
        eligible = {p.pokemon_id for p in catalog.entries_for_scope(current_id)}
        expected = [entry.pokemon_id for entry in dataset.entries if entry.pokemon_id in eligible][:10]
        self.assertTrue(expected)
        actual = catalog.entries_for_scope(current_id, usage_limit=10)
        self.assertEqual([p.pokemon_id for p in actual], expected)

    def test_national_dex_uses_current_regulation_usage(self) -> None:
        catalog = TrainerCatalog()
        current_id = catalog.scopes[0].key
        dataset = catalog.usage_dataset_for_scope(current_id)
        self.assertEqual(catalog.usage_dataset_for_scope("all"), dataset)
        if dataset is None:
            for key in (current_id, "all"):
                with self.assertRaisesRegex(ValueError, "No usage data"):
                    catalog.entries_for_scope(key, usage_limit=10)
            return
        eligible = {p.pokemon_id for p in catalog.entries_for_scope("all")}
        expected = [entry.pokemon_id for entry in dataset.entries if entry.pokemon_id in eligible][:10]
        self.assertTrue(expected)
        national = catalog.entries_for_scope("all", usage_limit=10)
        self.assertEqual([p.pokemon_id for p in national], expected)


class QuizSessionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.pool = (
            quiz_pokemon(1, 45),
            quiz_pokemon(2, 80),
            quiz_pokemon(3, 100),
        )

    def test_exact_and_inexact_answers_update_score(self) -> None:
        session = QuizSession(self.pool, rng=random.Random(7))
        exact_result = session.submit(session.current.base_speed)
        self.assertTrue(exact_result.is_exact)
        self.assertEqual(session.exact, 1)
        self.assertEqual(session.current_streak, 1)
        self.assertTrue(session.advance())

        high_result = session.submit(session.current.base_speed + 5)
        self.assertEqual(high_result.direction, "high")
        self.assertEqual(session.exact, 1)
        self.assertEqual(session.total_absolute_error, 5)
        self.assertEqual(session.mean_absolute_error, 2.5)
        self.assertEqual(session.current_streak, 0)
        self.assertTrue(session.advance())

    def test_reveal_counts_as_incorrect_but_not_as_a_guess(self) -> None:
        session = QuizSession(self.pool, rng=random.Random(1))
        result = session.submit(None)

        self.assertEqual(result.direction, "revealed")
        self.assertEqual(session.answered, 1)
        self.assertEqual(session.guessed, 0)
        self.assertEqual(session.mean_absolute_error, 0.0)

    def test_selected_mega_form_is_used_for_the_answer(self) -> None:
        base_form = quiz_pokemon(10, 50)
        mega_form = quiz_pokemon(11, 90)
        session = QuizSession((base_form,), rng=random.Random(2))

        result = session.submit(90, pokemon=mega_form)

        self.assertTrue(result.is_exact)
        self.assertEqual(result.pokemon, mega_form)

    def test_endless_game_has_no_repeat_before_pool_is_exhausted(self) -> None:
        session = QuizSession(self.pool, rng=random.Random(4))
        seen: list[int] = []
        for _ in self.pool:
            seen.append(session.current.pokemon_id)
            session.submit(session.current.base_speed)
            self.assertTrue(session.advance())

        self.assertEqual(len(set(seen)), len(self.pool))


if __name__ == "__main__":
    unittest.main()

