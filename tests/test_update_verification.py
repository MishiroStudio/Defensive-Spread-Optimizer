"""Tests for independent verification inputs and missing offline thumbnails."""
import hashlib
from pathlib import Path
import tempfile
import unittest

from PIL import Image
from tools import verify_data_update as verify, update_thumbnails as thumbs


class VerificationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.project = self.root / "project"
        self.project.mkdir()
        for dirname in verify.ROOT_DIRS:
            path = self.project / dirname
            path.mkdir()
            (path / "input.txt").write_text(dirname)

    def test_fingerprint_ignores_generated_output_and_detects_source_edits(self):
        before = verify.fingerprint(self.project)
        path = self.project / "apps/website/public/data"
        path.mkdir(parents=True)
        (path / "moves.json").write_text("stale")
        self.assertEqual(verify.fingerprint(self.project), before)
        (self.project / "tools/input.txt").write_text("new")
        self.assertNotEqual(verify.fingerprint(self.project), before)

    def test_overlay_copies_exact_staged_bytes_not_production(self):
        stage = self.root / "stage"
        target = self.root / "test-copy"
        for root, content in ((stage, b"new"), (target, b"old")):
            (root / "data").mkdir(parents=True)
            (root / "data/moves.json").write_bytes(content)
        verify.apply_staged_files(stage, target, {"data/moves.json": hashlib.sha256(b"new").hexdigest()})
        self.assertEqual((target / "data/moves.json").read_bytes(), b"new")
        with self.assertRaisesRegex(ValueError, "changed before verification"):
            verify.apply_staged_files(stage, target, {"data/moves.json": "bad"})
        with self.assertRaisesRegex(ValueError, "Unsafe staged file"):
            verify.apply_staged_files(stage, target, {"../outside": "bad"})

    def test_copy_project_is_independent_and_skips_generated_data(self):
        npm = self.project / verify.DEPENDENCIES
        npm.mkdir(parents=True)
        (npm / "dependency.js").write_text("original")
        generated = self.project / "apps/website/public/data"
        generated.mkdir(parents=True)
        (generated / "moves.json").write_text("old")
        workspace = self.root / "copy"
        workspace.mkdir()
        verify.copy_project(self.project, workspace)
        self.assertFalse((workspace / "apps/website/public/data/moves.json").exists())
        self.assertEqual(verify.fingerprint(workspace), verify.fingerprint(self.project))
        (workspace / verify.DEPENDENCIES / "dependency.js").write_text("changed")
        self.assertEqual((npm / "dependency.js").read_text(), "original")


class ThumbnailTests(unittest.TestCase):
    def test_existing_home_without_list_creates_only_in_stage(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, stage = Path(tmp) / "live", Path(tmp) / "stage"
            home = root / thumbs.HOME / "new.png"
            home.parent.mkdir(parents=True)
            Image.new("RGBA", (150, 100), (10, 20, 30, 0)).save(home, "PNG")
            self.assertEqual(thumbs.prepare_thumbnails(root, stage), [(thumbs.LIST / "new.png").as_posix()])
            self.assertFalse((root / thumbs.LIST / "new.png").exists())
            with Image.open(stage / thumbs.LIST / "new.png") as image:
                self.assertEqual(image.size, (64, 43))
                self.assertEqual(image.mode, "RGBA")
            self.assertEqual(thumbs.prepare_thumbnails(root, stage), [])

    def test_existing_list_asset_never_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, stage = Path(tmp) / "live", Path(tmp) / "stage"
            for relative in (thumbs.HOME, thumbs.LIST):
                path = root / relative / "existing.png"
                path.parent.mkdir(parents=True)
                Image.new("RGBA", (1, 1)).save(path, "PNG")
            self.assertEqual(thumbs.prepare_thumbnails(root, stage), [])
            self.assertFalse(stage.exists())


if __name__ == "__main__":
    unittest.main()
