"""从本人原稿提取 PPT 备稿。只读周报，绝不调用 GitHub 或改动上传内容。"""

import argparse
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path

from weekly_format import decode, monday, parse_report, title


def plain(text):
    text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
    text = re.sub(r"<br\s*/?>", "，", text, flags=re.IGNORECASE)
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    return text.replace(r"\|", "|").strip()


def extract(raw, day):
    text = decode(raw)
    name, _ = title(text)
    report = parse_report(raw, name, day)
    start = monday(day)
    reported = start - timedelta(days=7)
    topics, rows = {}, {}
    cleaned = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
    context = "\n".join(
        s for line in cleaned.splitlines() if (s := line.strip()) and not s.startswith(("#", "|"))
    )
    for i, table in enumerate(report.tables):
        for k, fields in enumerate(table, 1):
            num, topic, task, result = map(plain, fields)
            ref = ("S" if i == 0 else "P") + str(k)
            rows[ref] = {"number": num, "direction": topic, "task": task, "result": result}
            if topic not in topics:
                topics[topic] = {
                    "topic": topic,
                    "refs": [],
                    "action": "",
                    "conclusion": "",
                    "principle": "",
                    "visual": None,
                    "progress": "",
                    "issue": "",
                    "ask": "",
                    "next": "",
                    "cue": "",
                }
            item = topics[topic]
            item["refs"].append(ref)
            key = "progress" if i == 0 else "next"
            detail = "，".join(dict.fromkeys([task, result]))
            item[key] = "。".join(v for v in (item[key], detail) if v)
    return {
        "project": report.project,
        "week": f"{reported:%Y.%m.%d}–{start - timedelta(days=1):%Y.%m.%d}",
        "planWeek": f"{start:%Y.%m.%d}–{start + timedelta(days=6):%Y.%m.%d}",
        "rows": rows,
        "context": context,
        "topics": list(topics.values()),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("--file", required=True, type=Path, help="UTF-8 周报原稿")
    p.add_argument("--date", type=date.fromisoformat, default=date.today(), help="计划周内的日期 YYYY-MM-DD")
    p.add_argument("--out", type=Path, help="新建供助手整理的 JSON 文件，默认输出到终端")
    args = p.parse_args()
    brief = extract(args.file.read_bytes(), args.date)
    body = json.dumps(brief, ensure_ascii=False, indent=2)
    if not args.out:
        print(body)
        return
    with args.out.open("x", encoding="utf-8") as f:
        f.write(body + "\n")
    print(
        f"已提取 {len(brief['rows'])} 条原文，按工作方向初分 {len(brief['topics'])} 组。请按技术点整理并核对。"
    )


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, OverflowError) as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
