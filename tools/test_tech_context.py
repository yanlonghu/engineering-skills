"""Offline checks using the synthetic examples shipped with the PPT skill."""
import json
import re
import runpy
import unittest
from decimal import Decimal
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / "general/tech-context-to-ppt"
check = runpy.run_path(str(SKILL / "scripts/check_story.py"))["check"]


def example(name):
    text = (SKILL / "references" / (name + ".md")).read_text(encoding="utf-8")
    return json.loads(re.search(r"```json\n(.*?)\n```", text, re.S)[1], parse_float=Decimal)


class StoryTests(unittest.TestCase):
    def test_direction_and_signed_change(self):
        doc = example("evidence")
        check(doc)
        pair = doc["slides"][0]["pairs"][0]
        pair.update(new=100, change_pct=25)
        with self.assertRaises(ValueError):
            check(doc)
        pair["result"] = "worse"
        check(doc)
        pair["change_pct"] = -25
        with self.assertRaises(ValueError):
            check(doc)

    def test_zero_baseline_and_concept_slides(self):
        doc = example("evidence")
        slide = doc["slides"][0]
        pair = slide["pairs"][0]
        pair.update(base=0, result="worse")
        with self.assertRaises(ValueError):
            check(doc)
        del pair["change_pct"]
        check(doc)
        del slide["pairs"]
        check(doc)
        slide["visual"] = " "
        with self.assertRaises(ValueError):
            check(doc)


class CapacityTests(unittest.TestCase):
    def setUp(self):
        self.doc = example("measurements")
        self.group = self.doc["capacities"]["A"]
        self.slides = self.doc["slides"]
        self.detail = self.slides[1]["capacity_claims"]["A"]

    def single(self, basis, **sample):
        self.group.update(basis=basis, samples=[sample])
        self.group.pop("owner", None)
        self.slides[0]["capacity_claims"]["A"].clear()
        self.detail.clear()

    def test_pooled_rates_and_unassigned(self):
        self.detail.update(net_before=20, released=14, unassigned=1.5, rate_pct=70)
        check(self.doc)
        # Averaging 80% and 66.67% equally would overstate the recovery rate.
        self.detail["rate_pct"] = 73.33
        with self.assertRaisesRegex(ValueError, "rate_pct"):
            check(self.doc)

    def test_stale_summary(self):
        self.slides[0]["capacity_claims"]["A"]["rate_pct"] = 63.64
        with self.assertRaisesRegex(ValueError, "rate_pct"):
            check(self.doc)

    def test_unknown_baseline_only_allows_difference(self):
        self.single("unknown", before=4, after=6)
        self.detail["released"] = -2
        check(self.doc)
        for metric in ("rate_pct", "net_before", "net_after", "known_pct", "unassigned"):
            with self.subTest(metric=metric), self.assertRaises(ValueError):
                self.detail[metric] = 0
                check(self.doc)
            del self.detail[metric]
        self.group["samples"][0]["idle"] = 1
        with self.assertRaises(ValueError):
            check(self.doc)

    def test_rounding_matches_declared_precision(self):
        self.single("measured", before=33, after=32, idle=1)
        self.detail["rate_pct"] = Decimal("3.13")
        check(self.doc)
        self.detail["rate_pct"] = Decimal("3.12")
        with self.assertRaises(ValueError):
            check(self.doc)

    def test_zero_residual_has_no_attribution_ratio(self):
        self.single("measured", before=8, after=2, idle=2, confirmed=0)
        self.group["owner"] = "pool"
        self.detail.update(net_after=0, rate_pct=100, unassigned=0)
        check(self.doc)
        self.detail["known_pct"] = 0
        with self.assertRaises(ValueError):
            check(self.doc)

    def test_check_each_sample_before_aggregation(self):
        for bad in ({"confirmed": 3}, {"confirmed": -1}, {"after": 1},
                    {"before": 2}, {"idle": -1}, {"after": True},
                    {"after": "4"}, {"after": float("inf")}, {"extra": 1}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                doc = example("measurements")
                doc["capacities"]["A"]["samples"][0].update(bad)
                check(doc)

    def test_require_matching_evidence_and_attribution(self):
        for field in ("owner", "unit", "scope", "samples", "basis", "refs"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                doc = example("measurements")
                del doc["capacities"]["A"][field]
                check(doc)
        for field in ("idle", "confirmed"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                doc = example("measurements")
                del doc["capacities"]["A"]["samples"][1][field]
                check(doc)

    def test_source_coverage(self):
        for refs in (["run"], ["run", "peer", "other"]):
            with self.subTest(refs=refs), self.assertRaises(ValueError):
                self.slides[0]["refs"] = refs
                check(self.doc)

    def test_reject_unknown_series_or_metric(self):
        for claims in ({"absent": {}}, {"A": {"rate": 70}}, {"A": {"rate_pct": True}}):
            with self.subTest(claims=claims), self.assertRaises(ValueError):
                self.slides[0]["capacity_claims"] = claims
                check(self.doc)

    def test_exclusion_applies_to_group_metadata(self):
        self.group["scope"] = "withdrawn"
        self.doc["exclude"] = ["WITHDRAWN"]
        with self.assertRaises(ValueError):
            check(self.doc)
