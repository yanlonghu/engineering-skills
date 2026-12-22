"""CLI regression checks for the shipped PPT template, CSV examples and trace mappings."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
PPT = ROOT / "general/academic-gyq-ppt"
KDA = ROOT / "scenarios/inference/optimize-kda-boundaries"
TRACE = ROOT / "scenarios/accelerators/ascend-npu-pipeline-capture"
AB = ROOT / "scenarios/inference/benchmark-inference-ab"


class CliCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)

    def cli(self, script, *args, code=0):
        result = subprocess.run([sys.executable, "-B", str(script), *map(str, args)],
                                cwd=self.work, text=True, capture_output=True)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(result.returncode, code, result.stderr + result.stdout)
        return result.stdout


class StreamingTests(CliCase):
    def setUp(self):
        super().setUp()
        text = (AB / "references/paired.md").read_text(encoding="utf-8")
        self.base, self.new = map(json.loads, re.findall(r"```json\n(.*?)\n```", text, re.S))

    def compare(self, code=0):
        for name, rows in [("base", self.base), ("new", self.new)]:
            (self.work / name).write_text(json.dumps(rows))
        out = self.cli(AB / "scripts/paired.py", "base", "new", code=code)
        return json.loads(out) if out else None

    def test_concurrent_window_and_chunk_sizes(self):
        result = self.compare()
        self.assertEqual(result["ttft_ms"], dict(n=2, base=15, candidate=17, delta=2))
        self.assertEqual(result["tpot_ms"], dict(n=1, base=10, candidate=6, delta=-4))
        self.assertEqual(result["output_tokens_per_s"], dict(base=120, candidate=150, delta=30))

    def test_partial_runs_have_no_throughput(self):
        for change in [dict(status="truncated"), dict(output_id="other"), dict(input_tokens=16)]:
            with self.subTest(change=change):
                self.new[0] = {**self.base[1], **change}
                result = self.compare(1)
                self.assertEqual(list(result["unpaired"]), ["b"])
                self.assertEqual(result["ttft_ms"]["n"], 1)
                self.assertNotIn("output_tokens_per_s", result)
        del self.new[0]
        self.assertEqual(self.compare(1)["unpaired"]["b"], "missing candidate")

    def test_all_tokens_in_first_chunk_on_one_side(self):
        self.new[1].update(first_tokens=5, last_ms=12)
        self.assertEqual(self.compare()["tpot_ms"], {"n": 0})

    def test_invalid_run(self):
        original = self.new[0]
        for bad in [dict(first_tokens=True), dict(first_ms=50), dict(output_id=""),
                    dict(last_ms=float("nan")), dict(id="a"), dict(first_tokens=2)]:
            with self.subTest(bad=bad):
                self.new[0] = {**original, **bad}
                self.compare(2)

    def test_duplicate_json_column(self):
        raw = json.dumps(self.base)
        (self.work / "base").write_text(raw)
        (self.work / "new").write_text(raw.replace('"first_ms": 10', '"first_ms": 2, "first_ms": 10'))
        self.cli(AB / "scripts/paired.py", "base", "new", code=2)


class SlideTests(CliCase):
    def check_edit(self, part, edit, code):
        template = PPT / "assets/academic-template.pptx"
        modified = self.work / "copy.pptx"
        with ZipFile(template) as src, ZipFile(modified, "w") as dest:
            self.assertIn(part, src.namelist())
            for name in src.namelist():
                data = src.read(name)
                dest.writestr(name, edit(data) if name == part else data)
        self.cli(PPT / "scripts/check_unchanged.py", template, modified, "--allow", "1-2", code=code)

    def test_only_selected_content_can_change(self):
        for page, code in [(1, 0), (3, 1)]:
            self.check_edit(f"ppt/slides/slide{page}.xml", lambda b: b + b"\n", code)

    def test_allowed_pages_cannot_swap(self):
        def swap(data):
            root = ET.fromstring(data)
            slides = root.find("{*}sldIdLst")
            slides[0], slides[1] = slides[1], slides[0]
            return ET.tostring(root)
        self.check_edit("ppt/presentation.xml", swap, 1)

    def test_duplicate_slide_is_invalid(self):
        def duplicate(data):
            root = ET.fromstring(data)
            slides = root.find("{*}sldIdLst")
            slides[1] = slides[0]
            return ET.tostring(root)
        self.check_edit("ppt/presentation.xml", duplicate, 2)


class BoundaryTests(CliCase):
    def setUp(self):
        super().setUp()
        guide = (KDA / "references/validation.md").read_text(encoding="utf-8")
        self.baseline, self.candidate = re.findall(r"```csv\n(.*?)\n```", guide, re.S)
        (self.work / "new.csv").write_text(self.candidate, encoding="utf-8")

    def compare(self, baseline, code):
        (self.work / "old.csv").write_text(baseline, encoding="utf-8")
        return self.cli(KDA / "scripts/compare.py", "old.csv", "new.csv", "--block", 64, code=code)

    def test_out_of_order_pairs(self):
        rows = self.compare(self.baseline, 0).splitlines()
        savings = {r.split(",")[0]: r.split(",")[-1] for r in rows[1:]}
        self.assertEqual(savings["cross/open"], "2.000000")
        self.assertEqual(savings["all"], "1.666667")

    def test_malformed_or_unmatched_rows(self):
        duplicate = "\n".join(line + "," + line.split(",")[-1] for line in self.baseline.splitlines())
        self.compare(duplicate, 2)
        for before, after in [("commit_ms", "unknown"), ("4,1", "4,1,9"),
                              ("a,55", "a,56"), ("4,1", "4"), ("4,1", "nan,1")]:
            with self.subTest(after=after):
                self.compare(self.baseline.replace(before, after), 2)


class CaptureTests(CliCase):
    def setUp(self):
        super().setUp()
        self.data = self.work / "capture.json"
        self.map = self.work / "map.json"
        self.data.write_text("[[7,9,12]]")
        self.mapping(start=1, end=2)

    def mapping(self, **slots):
        event = dict(name="copy", lane="AIC", kind="read", row=0, **slots)
        self.map.write_text(json.dumps(dict(title="test", events=[event])))

    def export(self, *args, output="trace.json", code=0):
        self.cli(TRACE / "scripts/phase_to_trace.py", self.data, self.map,
                 "--ticks-per-us", 1, "--output", output, *args, code=code)

    def test_protect_both_inputs_and_aliases(self):
        link = self.work / "alias.json"
        os.link(self.data, link)
        for path in [self.map, self.data, link]:
            with self.subTest(path=path):
                before = path.read_bytes()
                self.export(output=path, code=2)
                self.assertEqual(path.read_bytes(), before)

    def test_invalid_mapping_and_empty_windows(self):
        self.export("--window-us", 10, 30, code=2)
        self.export("--sample", 0, code=2)
        self.mapping(at=1, start=1, end=2)
        self.export(code=2)
        self.mapping(at=True)
        self.export(code=2)
        self.data.write_text("[[7,0,0]]")
        self.mapping(at=1)
        self.export(code=2)
        self.assertFalse((self.work / "trace.json").exists())

    def test_actual_invocation_and_clipping(self):
        self.data.write_text('{"op":[[[7,8,9]],[[7,9,12]]]}')
        self.export("--operator", "op", "--window-us", 3, 4)
        result = json.loads((self.work / "trace.json").read_text())
        self.assertEqual(result["metadata"]["source"]["sample"], 1)
        span = result["traceEvents"][-1]
        self.assertEqual((span["ts"], span["dur"]), (3, 1))
        self.assertEqual(span["args"]["measured_duration_us"], 3)

    def test_both_shipped_mappings(self):
        for name in ["moe-t0", "moe-t0-duration"]:
            self.map = TRACE / f"references/{name}.json"
            events = json.loads(self.map.read_text(encoding="utf-8"))["events"]
            cols = max(event[k] for event in events for k in ("at", "start", "end") if k in event)
            # A slot is an address, not a clock. The FC2 span starts at 112 and ends at 68.
            matrix = [[1] * (cols + 1) for _ in range(1 + max(e["row"] for e in events))]
            for event in events:
                if "end" in event:
                    row = matrix[event["row"]]
                    row[event["end"]] = row[event["start"]] + 1
            self.data.write_text(json.dumps(matrix))
            self.export("--format", "mindstudio")
            output = json.loads((self.work / "trace.json").read_text(encoding="utf-8"))
            self.assertEqual(sum(item["ph"] != "M" for item in output), len(events))
