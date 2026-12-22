#!/usr/bin/env python3
"""Check structured slide claims without accessing source files or networks."""
import json
import sys
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path


def need(ok, where, message):
    if not ok:
        raise ValueError(f"{where} · {message}")


def string(x):
    return isinstance(x, str) and bool(x.strip())


def number(v, key):
    need(type(v) in (int, float, Decimal), key, "需要数字")
    d = Decimal(str(v))
    need(d.is_finite(), key, "数值必须有限")
    return d


def compare(p, loc):
    need(isinstance(p, dict), loc, "比较项应为对象")
    for k in ("metric", "unit", "scope"):
        need(string(p.get(k)), loc, "缺少 " + k)
    start, end = (number(p.get(k), loc + " " + k) for k in ("base", "new"))
    direction = p.get("better")
    need(direction in ("higher", "lower"), loc, "缺少好坏方向")
    delta = end - start
    gain = delta if direction == "higher" else -delta
    result = "better" if gain > 0 else "worse" if gain < 0 else "equal"
    need(result == p.get("result"), loc, "实际方向为 " + result)
    rate = 100 * delta / start if start > 0 else None
    if "change_pct" in p:
        need(rate is not None, loc, "非正基线请只写绝对变化")
        estimate = number(p["change_pct"], loc)
        need(abs(estimate - rate) <= Decimal("0.01"), loc, f"百分比不符，实际 {rate:+.3f}%")
    rel = "" if rate is None else f" ({rate:+.2f}%)"
    return f"{loc} {p['metric']} {delta:+f} {p['unit']}{rel} {result}"


def references(item, sources, loc):
    refs = item.get("refs")
    need(isinstance(refs, list) and refs and all(string(k) and k in sources for k in refs),
         loc, "引用为空或来源不存在")
    return refs


def derive_capacity(group, sources, loc):
    """Aggregate paired observations before dividing, keeping raw precision."""
    need(isinstance(group, dict), loc, "容量组应为对象")
    need(set(group) <= {"scope", "unit", "basis", "refs", "owner", "samples"}, loc, "未知容量组字段")
    for key in ("scope", "unit"):
        need(string(group.get(key)), loc, "缺少 " + key)
    references(group, sources, loc)
    basis = group.get("basis")
    need(basis in ("measured", "peer", "unknown"), loc, "缺少有效的本底来源 basis")
    samples = group.get("samples")
    need(isinstance(samples, list) and samples, loc, "缺少配对观测")
    fields = {"before", "after"}
    if basis != "unknown":
        fields.add("idle")
    if "owner" in group:
        need(string(group["owner"]) and basis != "unknown", loc, "归因需要明确的归属方和本底")
        fields.add("confirmed")
    before = after = idle = confirmed = Decimal(0)
    for i, sample in enumerate(samples, 1):
        pos = f"{loc} 样本{i}"
        need(isinstance(sample, dict) and set(sample) == fields, pos, "需要字段 " + ", ".join(sorted(fields)))
        values = {k: number(v, pos + " " + k) for k, v in sample.items()}
        b, a = values["before"], values["after"]
        floor, known = values.get("idle", 0), values.get("confirmed", 0)
        need(min(values.values()) >= 0, pos, "容量不能为负")
        if basis != "unknown":
            need(b > floor and a >= floor, pos, "运行净占用应为正，暂停净残留不能为负")
            need(known <= a - floor, pos, "已归属量超过净残留")
        before += b
        after += a
        idle += floor
        confirmed += known

    n = len(samples)
    result = {"released": (before - after) / n}
    if basis != "unknown":
        result.update(net_before=(before - idle) / n, net_after=(after - idle) / n,
                      rate_pct=100 * (before - after) / (before - idle))
    if "owner" in group:
        result["unassigned"] = (after - idle - confirmed) / n
        if after > idle:
            result["known_pct"] = 100 * confirmed / (after - idle)
    return result


def check_claims(claims, groups, derived, refs, loc):
    need(isinstance(claims, dict), loc, "capacity_claims 应为对象")
    for name, metrics in claims.items():
        pos = f"{loc} 容量组 {name}"
        need(name in groups, pos, "容量组不存在")
        need(set(groups[name]["refs"]).issubset(refs), pos, "缺少该组所用来源")
        need(isinstance(metrics, dict), pos, "指标应为对象")
        for key, expected in metrics.items():
            need(key in derived[name], pos, f"无法推导 {key}，请核对本底、归因与分母")
            value = number(expected, pos + " " + key)
            precision = Decimal(1).scaleb(min(0, value.as_tuple().exponent))
            actual = derived[name][key].quantize(precision, rounding=ROUND_HALF_UP)
            need(value == actual, pos, f"{key} 不符，按本页精度应为 {actual}")


def check(doc):
    need(isinstance(doc, dict), "plan", "应为对象")
    sources, slides, excluded = doc.get("sources"), doc.get("slides"), doc.get("exclude", [])
    need(isinstance(sources, dict) and sources and
         all(string(k) and string(v) for k, v in sources.items()), "sources", "需要来源位置")
    need(isinstance(slides, list) and slides, "slides", "至少一页")
    need(isinstance(excluded, list) and all(string(s) for s in excluded), "exclude", "需要非空词列表")
    groups = doc.get("capacities", {})
    need(isinstance(groups, dict) and all(string(k) for k in groups), "capacities", "需要具名容量组")
    derived = {k: derive_capacity(v, sources, f"容量组 {k}") for k, v in groups.items()}
    out = []
    for name, values in derived.items():
        group = groups[name]
        metrics = " ".join(f"{k}={v:.8f}".rstrip("0").rstrip(".") for k, v in values.items())
        out.append(f"{name} · {group['scope']} · {group['unit']} · {group['basis']} · {metrics}")
    pair_count = 0
    for i, slide in enumerate(slides, 1):
        loc = f"第{i}项"
        need(isinstance(slide, dict), loc, "应为对象")
        for k in ("title", "mechanism", "visual"):
            need(string(slide.get(k)), loc, "缺少 " + k)
        refs = references(slide, sources, loc)
        claims = slide.get("capacity_claims", {})
        check_claims(claims, groups, derived, refs, loc)
        body = str((slide, [sources[k] for k in refs], [groups[k] for k in claims])).casefold()
        for word in excluded:
            need(word.casefold() not in body, loc, "出现排除项 " + word)
        pairs = slide.get("pairs", [])
        need(isinstance(pairs, list), loc, "pairs 应为列表")
        pair_count += len(pairs)
        for j, pair in enumerate(pairs, 1):
            out.append(compare(pair, loc + f" 对照{j}"))
    summary = f"通过 · {len(slides)} 项 · {pair_count} 组对照"
    return out + [summary + (f" · {len(groups)} 组容量" if groups else "")]


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python3 check_story.py plan.json")
    try:
        data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"), parse_float=Decimal)
        print("\n".join(check(data)))
    except (OSError, ValueError, InvalidOperation, ArithmeticError) as exc:
        sys.exit(str(exc))
