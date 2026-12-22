"""Offline checks for the weekly-report entry. Never contact a real service."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "scenarios/reporting/upload-weekly-report"
sys.path.insert(0, str(SKILL / "scripts"))
import prepare_ppt
import upload


class ReportTests(unittest.TestCase):
    def test_periods(self):
        raw = """# 测试甲｜模拟服务周报
## 一、上周工作总结（12.28–01.03）
| 序号 | 工作方向 | 工作内容 | 成果与进展 |
| --- | --- | --- | --- |
| 1 | 查询 | 验证重试 | 已通过 |
## 二、本周工作计划（01.04–01.10）
| 序号 | 工作方向 | 计划内容 | 预期目标 |
| --- | --- | --- | --- |
| 1 | 查询 | 复测 | 统计延迟 |
""".encode()
        brief = prepare_ppt.extract(raw, date(2027, 1, 7))
        self.assertEqual(brief["week"], "2026.12.28–2027.01.03")
        self.assertEqual(brief["planWeek"], "2027.01.04–2027.01.10")
        self.assertEqual(brief["topics"][0]["refs"], ["S1", "P1"])
        self.assertNotIn("统计延迟", brief["topics"][0]["progress"])

    def test_team_configuration(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "team-repository.txt"
            self.assertEqual(upload.target(path), "")
            for item in ["x/y/../../z", "x/y\nx/z", "x/y?q=1", "https://example.invalid"]:
                path.write_text(item)
                self.assertEqual(upload.target(path), "")
            path.write_text("example/team-reports\n")
            self.assertEqual(upload.target(path), "example/team-reports")
            link = path.with_suffix(".link")
            link.symlink_to(path)
            self.assertEqual(upload.target(link), "")

    def test_no_default_destination(self):
        with patch.object(upload, "REPO", ""), patch.object(subprocess, "run") as run:
            with self.assertRaises(RuntimeError):
                upload.current_user(None)
            run.assert_not_called()

    @unittest.skipUnless(shutil.which("node"), "requires Node.js")
    def test_presentation(self):
        subprocess.run(["node", str(ROOT / "tools/weekly_report_test.mjs")], check=True)
