#!/usr/bin/env python3
"""按演示文稿顺序（含隐藏页）只读核对 PPTX。退出码 0 通过，1 需复核，2 检查失败。"""

import argparse
import hashlib
import posixpath
import re
import sys
import xml.etree.ElementTree as ET
from functools import lru_cache
from zipfile import BadZipFile, ZipFile


def allowed_pages(spec, count):
    pages = set()
    for token in spec.split(",") if spec is not None else []:
        match = re.fullmatch(r"([0-9]+)(?:-([0-9]+))?", token.strip())
        if not match:
            raise ValueError(f"页码格式错误 {token!r}")
        lo, hi = int(match[1]), int(match[2] or match[1])
        if not 1 <= lo <= hi <= count:
            raise ValueError(f"页码范围无效 {token!r}，全文共 {count} 页")
        pages.update(range(lo, hi + 1))
    return pages


def rel_path(part):
    folder, name = posixpath.split(part)
    return posixpath.join(folder, "_rels", name + ".rels")


def relationships(z, part):
    links = {}
    for rel in ET.fromstring(z.read(rel_path(part))):
        if rel.get("TargetMode") == "External":
            continue
        path = posixpath.join(posixpath.dirname(part), rel.attrib["Target"])
        links[rel.attrib["Id"]] = (rel.attrib["Type"].split("/")[-1],
                                   posixpath.normpath(path).lstrip("/"))
    return links


def slide_list(z):
    if len(z.namelist()) != len(set(z.namelist())):
        raise ValueError("压缩包内有同名部件")
    part = "ppt/presentation.xml"
    links = relationships(z, part)
    slides, ids, parts = [], set(), set()
    for node in ET.fromstring(z.read(part)).findall("{*}sldIdLst/{*}sldId"):
        rid, = [v for k, v in node.items() if k.endswith("}id")]
        kind, path = links[rid]
        if kind != "slide" or path not in z.NameToInfo:
            raise ValueError(f"幻灯片引用无效 {rid}")
        sid = node.get("id")
        if not sid or sid in ids or path in parts:
            raise ValueError(f"幻灯片 ID 缺失或页面重复 {rid}")
        ids.add(sid)
        parts.add(path)
        slides.append((sid, path))
    if not slides:
        raise ValueError("未找到幻灯片")
    return slides


def fingerprints(z, slides, allowed):
    @lru_cache(None)
    def digest(part):
        return hashlib.sha256(z.read(part)).digest()

    for page, (_, root) in enumerate(slides, 1):
        if page in allowed:
            continue
        files, pending = {}, [root]
        while pending:
            part = pending.pop()
            if part in files:
                continue
            files[part] = digest(part)
            rels = rel_path(part)
            if rels in z.NameToInfo:
                files[rels] = digest(rels)
                for kind, target in relationships(z, part).values():
                    # 跳过备注回链、跨页链接及母版指向其他版式的回链。
                    if kind == "slide" or (kind == "slideLayout" and part != root):
                        continue
                    pending.append(target)
        yield page, files


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog=(
        "按部件字节比较，重保存导致的 XML 改写也会报告。"
        "不检查全局设置、外链内容及渲染效果。"))
    parser.add_argument("before")
    parser.add_argument("after")
    parser.add_argument("--allow", help="允许改内容的页码，如 2,4-6。所有页仍检查身份与顺序")
    args = parser.parse_args()
    with ZipFile(args.before) as old, ZipFile(args.after) as new:
        a, b = slide_list(old), slide_list(new)
        if len(a) != len(b):
            print(f"总页数从 {len(a)} 变为 {len(b)}，无法逐页对照，请复核")
            return 1
        allowed = allowed_pages(args.allow, len(a))
        # The exception covers edits to these slides, never a change of slide order.
        for page, (old_slide, new_slide) in enumerate(zip(a, b), 1):
            if old_slide != new_slide:
                print(f"第 {page} 页的幻灯片 ID、部件路径或顺序改变，请复核")
                return 1
        changed = 0
        pairs = zip(fingerprints(old, a, allowed), fingerprints(new, b, allowed))
        for (page, x), (_, y) in pairs:
            diff = sorted(k for k in x.keys() | y.keys() if x.get(k) != y.get(k))
            if diff:
                changed += 1
                sample = "、".join(diff[:3]) + ("等" if len(diff) > 3 else "")
                print(f"第 {page} 页有 {len(diff)} 项差异，涉及 {sample}")
        print(f"共 {len(a)} 页，跳过 {len(allowed)} 页，核对 {len(a) - len(allowed)} 页，{changed} 页需复核")
        return int(bool(changed))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, BadZipFile, ET.ParseError, KeyError, ValueError, RuntimeError) as exc:
        print(f"检查失败，{exc}", file=sys.stderr)
        sys.exit(2)
