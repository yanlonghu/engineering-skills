"""Snapshot dav_c220 MIX 1:2 CAModel instruction dumps, including partial tmp_dump."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re

LINE = re.compile(rb"\[(\d+)\]\s+\(PC: (0x[\da-fA-F]+)\).*?\(Binary: [^)]+\)\s+(\w+)")
ARG = re.compile(rb"(?:XT:X\d+=|UIMM:)(0x[\da-fA-F]+|\d+)(?:,|\s|$)")
OPS = (b"WAIT_FLAG_DEV", b"WAIT_FLAG_DEVI", b"SET_CROSS_CORE")


def read_file(path):
    size = path.stat().st_size
    with path.open("rb") as f:
        data = f.read(size)
    body, _, partial = data.rpartition(b"\n")
    lines = body.splitlines()
    events = []
    end = 0
    last = None
    counts = Counter()
    for line in lines:
        if b"WAIT_FLAG_DEV" not in line and b"SET_CROSS_CORE" not in line and b" END" not in line:
            continue
        match = LINE.search(line)
        if not match:
            continue
        tick, pc, op = match.groups()
        if op == b"END":
            end += 1
            continue
        arg = ARG.search(line)
        if op not in OPS or not arg:
            continue
        raw = int(arg[1], 0)
        send = op == b"SET_CROSS_CORE"
        identifier = (raw >> 8) & 15 if send else raw
        key = (pc.decode(), op.decode(), raw)
        counts[key] += 1
        events.append(
            dict(
                tick=int(tick),
                pc=key[0],
                op=key[1],
                raw=raw,
                occurrence=counts[key],
                flag=identifier,
                mode=((raw >> 4) & 3 if send else None),
            )
        )
    for line in reversed(lines[-12:]):
        m = LINE.search(line)
        if m:
            last = [int(m[1]), m[2].decode(), m[3].decode()]
            break
    if not last and size and not partial:
        raise ValueError(f"Unknown dump format: {path}")
    return dict(size=len(data), last=last, partial_bytes=len(partial), end=end), events


def event_key(ev):
    return ev["pc"], ev["op"], ev["raw"], ev["occurrence"]


def signature(events):
    return " ".join(
        f"+{e['mode']}/{e['flag']}" if e["mode"] is not None else f"-{e['flag']}" for e in events
    )


def report(root, groups, previous):
    root = root.resolve()
    if not root.is_dir() or groups < 1:
        raise ValueError("Specify an existing dump directory and a positive --groups")
    # CAModel may create placeholders for every physical group. Allow
    # unused groups only outside the explicit launch and only if both logs are empty.
    expected = {
        f"core{g}.{cpu}.{kind}.dump"
        for g in range(groups)
        for cpu in ("cubecore0", "veccore0", "veccore1")
        for kind in ("instr_log", "instr_popped_log")
    }
    found = {
        p.name for kind in ("instr_log", "instr_popped_log") for p in root.glob(f"core*.{kind}.dump")
    }
    if expected - found:
        raise ValueError(f"Missing MIX files: {sorted(expected-found)[:3]}")
    spare = found - expected
    for name in spare:
        if (root / name).stat().st_size or not re.match(r"core[0-9]+\.(cubecore0|veccore[01])\.", name):
            raise ValueError(f"Unexpected active lane {name}. Check launch and --groups")
    lanes = {}
    clusters = defaultdict(list)
    for group in range(groups):
        for cpu in ("cubecore0", "veccore0", "veccore1"):
            name = f"core{group}.{cpu}"
            completed, done = read_file(root / f"{name}.instr_log.dump")
            issued, starts = read_file(root / f"{name}.instr_popped_log.dump")
            keys = {event_key(e) for e in done}
            pending = [e for e in starts if event_key(e) not in keys and e["mode"] is None]
            lanes[name] = dict(
                done=completed,
                issued=issued,
                recent=done[-8:],
                issued_tail=starts[-8:],
                unmatched_waits=pending,
            )
            pcs = tuple(e["pc"] for e in pending[-3:])
            clusters[(cpu, signature(done[-5:]), signature(pending[-3:]), pcs)].append(group)
    out = dict(
        root=str(root),
        empty_extra_files=len(spare),
        unmatched_wait_count=sum(len(v["unmatched_waits"]) for v in lanes.values()),
        groups=groups,
        lanes=lanes,
        completed_lanes=sum(v["done"]["end"] == 1 for v in lanes.values()),
        clusters=[
            dict(cpu=k[0], tail=k[1], unmatched=k[2], wait_pc=k[3], blocks=v)
            for k, v in clusters.items()
        ],
    )
    if previous is not None:
        prev = json.loads(previous.read_text())
        if prev["root"] != str(root) or set(prev["lanes"]) != set(lanes):
            raise ValueError("Compare snapshots of the same run, directory and MIX layout")
        out["changed_lanes"] = [k for k, v in lanes.items() if v != prev["lanes"][k]]
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("dump", type=Path, help="device0/tmp_dump while running, or dump after export")
    ap.add_argument("--groups", type=int, required=True)
    ap.add_argument("--previous", type=Path, help="Earlier JSON snapshot of this directory")
    args = ap.parse_args()
    print(json.dumps(report(args.dump, args.groups, args.previous), separators=(",", ":")))
