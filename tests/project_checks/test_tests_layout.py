import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TESTS = ROOT / "tests"
SRC = ROOT / "src"


def _dirs(base):
    return [
        p
        for p in base.rglob("*")
        if p.is_dir() and "__pycache__" not in p.relative_to(base).parts
    ]


def _test_files():
    return [
        p
        for p in TESTS.rglob("test*.py")
        if "__pycache__" not in p.relative_to(TESTS).parts
    ]


class TestsLayoutTests(unittest.TestCase):
    def test_no_test_scripts_in_tests_root(self):
        found = sorted(p.name for p in TESTS.glob("*.py"))
        self.assertEqual(found, [], f"python files directly in tests/: {found}")

    def test_no_folder_mirrors_src(self):
        src_names = {p.name for p in SRC.iterdir() if p.is_dir() and p.name != "__pycache__"}
        mirrored = sorted(
            str(p.relative_to(ROOT)) for p in _dirs(TESTS) if p.name in src_names
        )
        self.assertEqual(mirrored, [], f"tests/ folders mirroring src/: {mirrored}")

    def test_every_test_folder_is_discoverable(self):
        missing = set()
        for f in _test_files():
            folder = f.parent
            while folder != TESTS:
                if not (folder / "__init__.py").exists():
                    missing.add(str(folder.relative_to(ROOT)))
                folder = folder.parent
        self.assertEqual(sorted(missing), [], f"folders missing __init__.py: {sorted(missing)}")

    def test_tests_root_has_no_init(self):
        self.assertFalse((TESTS / "__init__.py").exists(), "tests/__init__.py must not exist")

    def test_test_basenames_are_unique(self):
        seen = {}
        for f in _test_files():
            seen.setdefault(f.name, []).append(str(f.relative_to(ROOT)))
        dupes = {k: v for k, v in seen.items() if len(v) > 1}
        self.assertEqual(dupes, {}, f"duplicate test basenames: {dupes}")


if __name__ == "__main__":
    unittest.main()
