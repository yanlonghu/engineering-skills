"""Compare matched serial Verify/Commit samples. See references/validation.md."""
import argparse
import csv
import math
from collections import defaultdict
from statistics import mean


def read(path, block):
    rows = {}
    with open(path, encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        fields = reader.fieldnames or []
        required = {"id", "position", "width", "advance", "verify_ms", "commit_ms"}
        if not required.issubset(fields) or len(set(fields)) != len(fields) or any(
            not name or name != name.strip() for name in fields
        ):
            raise ValueError(f"{path}: missing, duplicate or malformed CSV column name")
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f"{path} line {reader.line_num}: field count differs from header")
            key = row["id"].strip()
            p, w, a = (int(row[k]) for k in ("position", "width", "advance"))
            v, c = (float(row[k]) for k in ("verify_ms", "commit_ms"))
            if not key or key in rows:
                raise ValueError(f"{path}: missing or duplicate id {key!r}")
            if p < 0 or not 0 <= a <= w <= block or w == 0:
                raise ValueError(f"{key}: invalid position, width or advance")
            if not all(math.isfinite(t) and t >= 0 for t in (v, c, v + c)):
                raise ValueError(f"{key}: invalid time")
            rows[key] = (p, w, a), (v, c, v + c)
    if not rows:
        raise ValueError(f"{path}: no samples")
    return rows


def classify(n, left):
    return "open" if n < left else "exact" if n == left else "cross"


def compare(base, candidate, block):
    if base.keys() != candidate.keys():
        raise ValueError("unmatched sample ids")
    groups = defaultdict(list)
    for key, (state, old) in base.items():
        other, new = candidate[key]
        if state != other:
            raise ValueError(f"{key}: position, width or advance differs")
        p, w, a = state
        left = block - p % block
        verify, commit = classify(w, left), classify(a, left)
        for label in ("all", verify, f"{verify}/{commit}"):
            groups[label].append(old + new)
    return {k: (len(rows), tuple(map(mean, zip(*rows)))) for k, rows in groups.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    parser.add_argument("candidate")
    parser.add_argument("--block", type=int, required=True)
    args = parser.parse_args()
    try:
        data = compare(read(args.base, args.block), read(args.candidate, args.block), args.block)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, csv.Error) as exc:
        parser.error(str(exc))
    print("group,n,base_ms,candidate_ms,verify_saved_ms,commit_saved_ms,total_saved_ms")
    for label, (n, (v, c, t, nv, nc, nt)) in sorted(data.items()):
        print(f"{label},{n},{t:.6f},{nt:.6f},{v-nv:.6f},{c-nc:.6f},{t-nt:.6f}")


if __name__ == "__main__":
    main()
