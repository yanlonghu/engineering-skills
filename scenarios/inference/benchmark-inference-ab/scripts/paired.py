"""Compare one pair of deterministic streaming runs. See references/paired.md."""
import argparse
import json
import math
from pathlib import Path
from statistics import mean


def unique_fields(pairs):
    row = dict(pairs)
    if len(row) != len(pairs):
        raise ValueError("duplicate field in request record")
    return row


def read(path):
    rows = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_fields)
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"{path}: expected a non-empty request array")
    by_id = {}
    for line, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise ValueError(f"{path}: invalid request {line}")
        key = row.get("id")
        if not isinstance(key, str) or not key or key.strip() != key or key in by_id:
            raise ValueError(f"{path}: missing or duplicate request id at row {line}")
        by_id[key] = row
        status = row.get("status")
        if status in ("failed", "cancelled", "truncated"):
            continue
        if status != "ok" or not isinstance(row.get("output_id"), str) or not row["output_id"].strip():
            raise ValueError(f"{key}: invalid status or missing output_id")
        inputs, outputs, first = (row[k] for k in ("input_tokens", "output_tokens", "first_tokens"))
        if not all(type(n) is int for n in (inputs, outputs, first)) or inputs < 0 or not 1 <= first <= outputs:
            raise ValueError(f"{key}: invalid token counts")
        times = [row[k] for k in ("send_ms", "first_ms", "last_ms", "done_ms")]
        if not all(type(t) in (int, float) and math.isfinite(t) for t in times) or times != sorted(times):
            raise ValueError(f"{key}: invalid client timestamps")
        if first == outputs and times[1] != times[2]:
            raise ValueError(f"{key}: first chunk contains all tokens but first and last times differ")
    return by_id


def throughput(run):
    duration = max(r["done_ms"] for r in run.values()) - min(r["send_ms"] for r in run.values())
    if duration <= 0:
        raise ValueError("zero-length observation window")
    return sum(r["output_tokens"] for r in run.values()) * 1000 / duration


def metric(pairs):
    if not pairs:
        return {"n": 0}
    base, candidate = map(mean, zip(*pairs))
    return {"n": len(pairs), "base": base, "candidate": candidate, "delta": candidate - base}


def compare(base, candidate):
    mismatches, ttft, tpot = {}, [], []
    for key in sorted(base.keys() | candidate.keys()):
        old, new = base.get(key), candidate.get(key)
        if not old or not new:
            mismatches[key] = "missing base" if not old else "missing candidate"
        elif old["status"] != "ok" or new["status"] != "ok":
            mismatches[key] = f"{old['status']} / {new['status']}"
        elif any(old[k] != new[k] for k in ("input_tokens", "output_tokens", "output_id")):
            mismatches[key] = "token counts or output differ"
        else:
            ttft.append(tuple(r["first_ms"] - r["send_ms"] for r in (old, new)))
            if all(r["first_tokens"] < r["output_tokens"] for r in (old, new)):
                tpot.append(tuple((r["last_ms"] - r["first_ms"]) / (r["output_tokens"] - r["first_tokens"])
                                  for r in (old, new)))
    result = {"base_requests": len(base), "candidate_requests": len(candidate),
              "unpaired": mismatches, "ttft_ms": metric(ttft), "tpot_ms": metric(tpot)}
    if not mismatches:
        a, b = throughput(base), throughput(candidate)
        result["output_tokens_per_s"] = {"base": a, "candidate": b, "delta": b - a}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    try:
        result = compare(read(args.base), read(args.candidate))
        print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
    except (OSError, ValueError, KeyError, OverflowError) as exc:
        parser.error(str(exc))
    return int(bool(result["unpaired"]))


if __name__ == "__main__":
    raise SystemExit(main())
