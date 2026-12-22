"""Step 3a regression tests, version 1; independent of network/cache."""
import unittest
from tools.item_mechanics_champions import DE, mechanics_for, reviewed_rules, REVIEWED_EFFECT_HASHES
from tools.import_items_showdown import patch_mechanics, patch_test


class ChampionsItemMechanicsTests(unittest.TestCase):
    def test_all_twenty_have_rules(self):
        self.assertEqual(len(DE), 20)
        self.assertEqual(set(DE), set(REVIEWED_EFFECT_HASHES))
        for name in DE:
            tags, rules = mechanics_for(name)
            self.assertTrue(tags and rules)
            self.assertTrue(all(r['type'] and r['trigger'] for r in rules))

    def test_choice_and_vest(self):
        for item, stat in [('choice-band', 'attack'), ('choice-specs', 'special-attack'), ('assault-vest', 'special-defense')]:
            rules = mechanics_for(item)[1]
            self.assertEqual(rules[0]['stat'], stat)
            self.assertEqual(rules[0]['multiplier'], {'numerator': 3, 'denominator': 2})
            self.assertEqual(rules[1]['type'], 'restrict-move-selection' if item == 'assault-vest' else 'choice-lock')

    def test_gem_and_binding_band(self):
        gem = mechanics_for('normal-gem')[1][0]
        self.assertEqual(gem['type'], 'base-power-multiplier')
        self.assertEqual(gem['multiplier'], {'numerator': 5325, 'denominator': 4096})
        self.assertTrue(gem['consume_item'])
        binding = mechanics_for('binding-band')[1][0]
        self.assertEqual(binding['amount']['value'], {'numerator': 1, 'denominator': 6})
        self.assertNotEqual(binding['type'], 'duration-override')

    def test_terrain_seeds(self):
        for item, stat in [('electric-seed', 'defense'), ('grassy-seed', 'defense'), ('misty-seed', 'special-defense'), ('psychic-seed', 'special-defense')]:
            rule = mechanics_for(item)[1][0]
            self.assertEqual(rule['stages'], {stat: 1})
            self.assertTrue(rule['consume_item'])

    def test_changed_text_does_not_reuse_rules(self):
        self.assertIsNone(reviewed_rules({'api_name': 'choice-band', 'showdown_description_en': 'Doubles attack.'}))
        self.assertIsNone(mechanics_for('unknown'))

    def test_hook_is_idempotent(self):
        source = 'def build_item_mechanics(item):\n    return unstructured(item)\n'
        patched = patch_mechanics(source)
        self.assertIn('reviewed_rules(item)', patched)
        self.assertEqual(patch_mechanics(patched), patched)

    def test_strict_test_restoration(self):
        source = 'class ItemCatalogTests:\n    def test_current_regulation_has_fully_structured_mechanics(self):\n        known_missing = set()\n    def other(self):\n        pass\n'
        patched = patch_test(source)
        self.assertNotIn('known_missing', patched)
        self.assertIn('self.assertEqual(unstructured, []', patched)
        self.assertIn('def other(self):', patched)
        self.assertEqual(patch_test(patched), patched)
