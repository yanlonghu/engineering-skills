"""Run from the repo root with python -B -m unittest discover -s tools."""
import re
import tempfile
import unittest
from pathlib import Path

import yaml

import skills


class SkillTests(unittest.TestCase):
    def setUp(self):
        self.entries = skills.catalog()
        self.assertTrue(self.entries)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.parent = Path(tmp.name)

    def check_links(self, page, root):
        for link in re.findall(r'\]\(([^)]+)\)', page.read_text(encoding="utf-8")):
            path = link.split("#", 1)[0]
            if path and "://" not in path:
                target = (page.parent / path).resolve()
                self.assertTrue(target.is_relative_to(root.resolve()) and target.is_file(),
                                f"{page}: {link}")

    def test_independent_entries(self):
        readme = skills.ROOT / "README.md"
        self.check_links(readme, skills.ROOT)
        for name, path in self.entries.items():
            with self.subTest(name=name):
                _, header, body = path.read_text(encoding="utf-8").split("---", 2)
                meta = yaml.safe_load(header)
                self.assertEqual(meta["name"], name)
                self.assertTrue(meta["description"].strip())
                self.assertTrue(body.lstrip().startswith("# "))
                self.assertIn(path.relative_to(skills.ROOT).as_posix(), readme.read_text(encoding="utf-8"))
                ui = path.parent / "agents/openai.yaml"
                if ui.is_file():
                    prompt = yaml.safe_load(ui.read_text(encoding="utf-8"))["interface"]["default_prompt"]
                    self.assertIn("$" + name, prompt)
                for page in path.parent.rglob("*.md"):
                    self.check_links(page, path.parent)

    def test_bundle_is_self_contained(self):
        dest = skills.bundle(self.entries, self.parent)
        entry = dest / "SKILL.md"
        self.assertEqual(list(dest.rglob("SKILL.md")), [entry])
        _, header, body = entry.read_text(encoding="utf-8").split("---", 2)
        meta = yaml.safe_load(header)
        self.assertEqual(meta["name"], dest.name)
        self.assertLessEqual(len(meta["description"]), 1024)
        for name, source in self.entries.items():
            folder = dest / "references" / name
            guide = folder / "guide.md"
            self.assertIn(guide.relative_to(dest).as_posix(), body)
            self.assertEqual(guide.read_text(encoding="utf-8"), skills.guide(source))
            for resource in source.parent.rglob("*"):
                relative = resource.relative_to(source.parent)
                if relative.parts[0] not in {"assets", "references", "scripts"}:
                    continue
                if "__pycache__" in relative.parts or resource.name.startswith("."):
                    continue
                if resource.is_file() and resource.suffix != ".pyc":
                    self.assertEqual(resource.read_bytes(), (folder / relative).read_bytes())
        for page in dest.rglob("*.md"):
            self.check_links(page, dest)

    def test_linked_resources_do_not_escape_into_bundle(self):
        source = self.parent / "example"
        assets = source / "assets"
        assets.mkdir(parents=True)
        path = source / "SKILL.md"
        path.write_text("---\nname: example\n---\n# Example", encoding="utf-8")
        outside = self.parent / "outside"
        outside.write_text("private", encoding="utf-8")
        (assets / "link").symlink_to(outside)
        with self.assertRaises(ValueError):
            skills.bundle({"example": path}, self.parent)
        self.assertFalse((self.parent / skills.BUNDLE).exists())
        self.assertEqual(outside.read_text(encoding="utf-8"), "private")

    def test_subset_and_existing_install(self):
        name = "large-codebase-navigation"
        dest = skills.bundle({name: self.entries[name]}, self.parent)
        self.assertEqual(list((dest / "references").iterdir()), [dest / "references" / name])
        marker = dest / "SKILL.md"
        marker.write_text("local changes", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            skills.bundle(self.entries, self.parent)
        self.assertEqual(marker.read_text(encoding="utf-8"), "local changes")
