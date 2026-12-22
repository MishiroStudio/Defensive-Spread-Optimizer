"""Cordys Lab – snapshot interface tests, version 1."""
import json
import tempfile
import unittest
from pathlib import Path
from tools.showdown_data import TABLES, cache_path, load_snapshot, validate_snapshot

SHA = 'a' * 40

def fixture():
    return {'schema_version':1,'mod':'champions','commit':SHA,'tables':{t:{'test':{'data':{},'text':{'en':{},'de':{},'de_status':{}}}} for t in TABLES},'learnsets':{'test':{}},'type_chart':{'Normal':{}},'natures':{'test':{}},'names':{'test':{}},'format_candidates':[{'id':'test'}]}

class SnapshotTests(unittest.TestCase):
    def test_validation(self):
        validate_snapshot(fixture(), SHA)
    def test_wrong_commit(self):
        with self.assertRaises(ValueError):
            validate_snapshot(fixture(), 'b'*40)
    def test_empty_table(self):
        data = fixture()
        data['tables']['Moves'] = {}
        with self.assertRaises(ValueError):
            validate_snapshot(data, SHA)
    def test_pinned_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache=Path(tmp)
            cache_path(cache,SHA).write_text(json.dumps(fixture()))
            self.assertEqual(load_snapshot(SHA,cache),fixture())
    def test_invalid_ref(self):
        with self.assertRaises(ValueError):
            load_snapshot('--bad')

if __name__ == '__main__':
    unittest.main()
