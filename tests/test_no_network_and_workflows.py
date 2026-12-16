"""The app never reaches the internet or looks for updates; the GitHub workflows keep their promises.
(The workflow files exist in the public repository; tests/ here read them as text.)"""

import ast
import glob
import os
import unittest

from tests import PROJECT

NETWORK = {"urllib", "http", "socket", "requests", "ssl", "ftplib", "smtplib", "xmlrpc", "webbrowser"}


def app_sources():
    files = glob.glob(os.path.join(PROJECT, "*.py")) + glob.glob(os.path.join(PROJECT, "dev_only", "**", "*.py"), recursive=True)
    return sorted(files)


class NoNetwork(unittest.TestCase):
    def test_no_program_module_imports_anything_that_reaches_the_internet(self):
        """Catches: an update check, a download or any web access creeping into the app (it must never
        look for updates or show anything of the kind during a session)."""
        found = []
        for path in app_sources():
            for node in ast.walk(ast.parse(open(path, encoding="utf-8").read())):
                names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                    [node.module or ""] if isinstance(node, ast.ImportFrom) else []
                found += [f"{os.path.basename(path)}: {n}" for n in names if n.split(".")[0] in NETWORK]
        self.assertEqual(found, [])


class Workflows(unittest.TestCase):
    def read(self, name):
        with open(os.path.join(PROJECT, ".github", "workflows", name), encoding="utf-8") as f:
            return f.read()

    def test_release_publishes_only_after_the_build_and_checks_its_files(self):
        """Catches: a release that publishes without the build, or without the disk image and its checksum."""
        text = self.read("release.yml")
        self.assertIn("needs: [draft, package]", text)
        self.assertNotRegex(text.split("  publish:")[1], r"\n\s+if:")
        for name in ("mac-apple-silicon.dmg\"", "mac-apple-silicon.dmg.sha256\""):
            self.assertIn(name, text)
        # a release builds without re-testing only when dev-tests passed the very same files (tree hash)
        self.assertIn("HEAD^{tree}", text)
        self.assertIn("skip_tests: ${{ needs.tested.outputs.skip == 'true' }}", text)
        self.assertEqual(self.read("package.yml").count("if: ${{ !inputs.skip_tests }}"), 3)

    def test_the_package_runs_every_test_builds_checks_the_built_app_and_checksums(self):
        """Catches: a build step dropped from the one workflow that both test pushes and releases run."""
        text = self.read("package.yml")
        order = ["Check Tk works", "Tests (the whole suite)", "No test may have been skipped", "run: python tools/collect_notices.py",
                 "run: tools/build_app.sh", "work out its SHA-256", "tools/check_sha256.py", "gh release upload"]
        places = [text.index(part) for part in order]
        self.assertEqual(places, sorted(places))
        self.assertIn("macos-latest", text)
        self.assertNotIn("windows-latest", text)

    def test_tests_run_on_dev_tests_only(self):
        """Catches: the test workflow also running on main or tags (users update from those)."""
        text = self.read("tests.yml")
        self.assertIn("branches: [dev-tests]", text)
        self.assertNotIn("tags:", text)


if __name__ == "__main__":
    unittest.main()
