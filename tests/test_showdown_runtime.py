"""Offline unit tests for the runtime helper, version 1."""
import tempfile
import unittest
from pathlib import Path
from tools.showdown_runtime import checkout_showdown_source, showdown_ref_from_version

class RuntimeTests(unittest.TestCase):
    def test_version(self):
        sha = 'a' * 40
        self.assertEqual(showdown_ref_from_version('0.11.11+git.' + sha), sha)
        self.assertIsNone(showdown_ref_from_version('0.11.11'))
        self.assertIsNone(showdown_ref_from_version(None))
    def test_invalid_ref(self):
        with self.assertRaises(ValueError):
            checkout_showdown_source(Path('unused'), ref='--bad')
    def test_nonempty_destination(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / 'keep').write_text('unchanged')
            with self.assertRaises(ValueError):
                checkout_showdown_source(path)
            self.assertEqual((path / 'keep').read_text(), 'unchanged')

if __name__ == '__main__':
    unittest.main()
