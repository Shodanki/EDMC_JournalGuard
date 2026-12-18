# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
# SPDX-License-Identifier: MPL-2.0
# Copyright (c) 2026 Shodanki
"""Repository rules: licence headers, version, ZIP contents, no network, docstrings, docs."""

import ast
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = {".git", "__pycache__", "data"}
HEADER = "SPDX-License-Identifier: MPL-2.0"


def own_files(exts):
    """Every file of the repository with one of the extensions."""
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in files:
            if name.endswith(exts):
                yield os.path.join(base, name)


def modules():
    """The plugin's own modules (repository root)."""
    return sorted(os.path.join(ROOT, n) for n in os.listdir(ROOT) if n.endswith(".py"))


def read(path):
    """A file's text."""
    with open(path, encoding="utf-8") as fh:
        return fh.read()


class TestRepo(unittest.TestCase):
    """The rules every file of the repository keeps (CONTRIBUTING.md)."""

    def test_licence_headers(self):
        """Every own file carries the MPL-2.0 header, never Exhibit B."""
        files = list(own_files((".py", ".yml", ".md")))
        self.assertTrue(files)
        for path in files:
            text = read(path)
            self.assertIn(HEADER, text[:600], path)
            self.assertIn("Copyright (c) 2026 Shodanki", text[:600], path)
            self.assertNotIn("Incompatible With " + "Secondary Licenses", text, path)   # MPL Exhibit B

    def test_version(self):
        """SemVer in version.py."""
        m = re.search(r'^VERSION = "([^"]+)"$', read(os.path.join(ROOT, "version.py")), re.M)
        self.assertIsNotNone(m)
        self.assertRegex(m.group(1), r"^\d+\.\d+\.\d+$")

    def test_zip_keeps_only_runtime_files(self):
        """Tests, CI, docs and dotfiles stay out of the release ZIP; data/ is never committed."""
        attrs = read(os.path.join(ROOT, ".gitattributes"))
        for path in ("tests/", ".github/", "docs/", ".flake8", ".gitignore", ".gitattributes"):
            self.assertRegex(attrs, r"(?m)^%s export-ignore$" % re.escape(path), path)
        self.assertRegex(read(os.path.join(ROOT, ".gitignore")), r"(?m)^data/$")

    def test_no_network_no_processes(self):
        """No module can reach the network or start a process."""
        banned = {"socket", "urllib", "requests", "http", "subprocess", "ftplib", "smtplib"}
        for path in modules():
            for node in ast.walk(ast.parse(read(path))):
                names = []
                if isinstance(node, ast.Import):
                    names = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                    names = [node.module]
                for name in names:
                    self.assertNotIn(name.split(".")[0], banned, "%s imports %s" % (path, name))

    def test_docstrings(self):
        """Every module, public function, class and method has a docstring."""
        for path in modules():
            tree = ast.parse(read(path))
            self.assertTrue(ast.get_docstring(tree), path)
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and not node.name.startswith("_"):
                    self.assertTrue(ast.get_docstring(node), "%s: %s" % (path, node.name))

    def test_docs(self):
        """README and CONTRIBUTING links to local files exist; README names every setting; CHANGELOG has the version."""
        for doc in ("README.md", "CONTRIBUTING.md"):
            text = read(os.path.join(ROOT, doc))
            for target in re.findall(r"\]\(([^)#:]+)\)", text):
                self.assertTrue(os.path.exists(os.path.join(ROOT, target)), "%s links %s" % (doc, target))
        readme = read(os.path.join(ROOT, "README.md"))
        for setting in ("Keep a running copy of the journal and report rewrites", "Journal folder",
                        "Add the game's connection log (netLog) to reports", "netLog folder",
                        "Check my journals now", "Open data folder"):
            self.assertIn(setting, readme)
        version = re.search(r'VERSION = "([^"]+)"', read(os.path.join(ROOT, "version.py"))).group(1)
        self.assertIn("## %s" % version, read(os.path.join(ROOT, "CHANGELOG.md")))
        for name in sorted(n for n in os.listdir(ROOT) if n.endswith(".py")):
            if name != "__init__.py":
                self.assertIn("`%s`" % name, readme, "README files table: %s" % name)

    def test_readme_points_to_the_repository(self):
        """0.1.0 release: the install step names where the ZIP comes from, and the issue link
        uses the template that is really in the repository."""
        readme = read(os.path.join(ROOT, "README.md"))
        repo = "https://github.com/Shodanki/EDMC_JournalGuard"
        self.assertIn("(%s/releases)" % repo, readme)
        for template in re.findall(re.escape(repo) + r"/issues/new\?template=([\w.-]+)", readme):
            self.assertTrue(os.path.isfile(os.path.join(ROOT, ".github", "ISSUE_TEMPLATE", template)), template)


if __name__ == "__main__":
    unittest.main()
