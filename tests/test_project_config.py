import re
import unittest
from pathlib import Path
from urllib.parse import urlparse

try:
    import tomllib
except ModuleNotFoundError:  # Python < 3.11
    try:
        import tomli as tomllib
    except ModuleNotFoundError:
        tomllib = None

ROOT = Path(__file__).resolve().parents[1]


class ProjectConfigTests(unittest.TestCase):
    @unittest.skipIf(tomllib is None, "no TOML parser available")
    def test_pyproject_declares_pps_dependency(self):
        data = tomllib.loads((ROOT / "pyproject.toml").read_text())
        self.assertIn("pipeline-platform-scripts", data["project"]["dependencies"])
        indexes = {i["name"]: i for i in data["tool"]["uv"]["index"]}
        source = data["tool"]["uv"]["sources"]["pipeline-platform-scripts"]
        index = indexes[source["index"]]
        self.assertEqual(urlparse(index["url"]).hostname, "rb-artifactory.bosch.com")

    def test_workflow_verifies_pps_before_tests(self):
        text = (ROOT / ".github" / "workflows" / "scripts.yml").read_text()
        positions = [
            text.find(s)
            for s in ("uv sync", "pps --version", "unittest discover -s tests")
        ]
        self.assertNotIn(-1, positions)
        self.assertEqual(positions, sorted(positions))
        self.assertIsNone(re.search(r"-t\s+\.", text))


if __name__ == "__main__":
    unittest.main()
