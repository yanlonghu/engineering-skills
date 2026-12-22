"""只读取和检查团队周报格式。始终保留原始字节供上传和回读核对。"""

import re
from dataclasses import dataclass
from datetime import timedelta
from html import unescape
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[1] / "assets" / "TEMPLATE.md"
HEADERS = (["序号", "工作方向", "工作内容", "成果与进展"], ["序号", "工作方向", "计划内容", "预期目标"])
LABELS = ("一、上周工作总结", "二、本周工作计划")
# 同时识别 v4.1 中已从空表删除的占位符。
MARKERS = (
    "[姓名]",
    "[项目名称]",
    "[专项名称]",
    "[工作方向]",
    "[完成的工作]",
    "[交付物或量化成果]",
    "[计划开展的工作]",
    "[预期交付物或目标]",
    "[测试条件与对比基线]",
    "[可能的风险]",
)
PLACEHOLDERS = {"待填", "待填写", "待补充", "待完善", "todo", "tbd", "...", "…", "-", "--", "—"}


@dataclass
class Report:
    raw: bytes
    name: str
    project: str
    tables: list


def valid_name(name):
    name = name.strip()
    if (
        not name
        or name in {"姓名", "本人姓名", "你的姓名", "GitHub用户名"}
        or not any(c.isalpha() for c in name)
        or re.search(r'[\\/<>:"|｜?*\[\]{}\x00-\x1f\x7f]', name)
        or ".." in name
        or name.startswith(".")
    ):
        raise ValueError("请提供本人署名，不要填写路径或占位符。")
    return name


def monday(day):
    return day - timedelta(days=day.weekday())


def destination(name, day):
    start = monday(day)
    return f"reports/{start:%Y/%m-%d}/{valid_name(name)}{start:%Y%m%d}.md"


def periods(day):
    start = monday(day)
    return tuple(f"{d:%m.%d}–{d + timedelta(days=6):%m.%d}" for d in (start - timedelta(days=7), start))


def blank(name, day, project=None):
    if project is not None:
        project = project.strip()
        if (
            not project
            or re.search(r"[\x00-\x1f\x7f\u2028\u2029]", project)
            or visible_value(project) in PLACEHOLDERS | {""}
        ):
            raise ValueError("请提供单行项目名称。")
    prev, current = periods(day)
    return (
        TEMPLATE.read_text(encoding="utf-8")
        .replace("MM.DD–MM.DD", prev, 1)
        .replace("MM.DD–MM.DD", current, 1)
        .replace("[姓名]", valid_name(name) if name is not None else "[姓名]", 1)
        .replace("[项目名称]", project or "[项目名称]", 1)
    )


def cells(line):
    return [v.strip() for v in re.split(r"(?<!\\)\|", line[1:-1])]


def visible_value(value):
    value = re.sub(r"<!--.*?-->|</?[a-zA-Z][\w-]*(?:\s[^<>]*)?/?>", "", value)
    value = re.sub(r"(?<!!)\[\s*\]\([^)]*\)", "", value)
    value = re.sub(r"[\s*_~\x60\u200b-\u200d\ufeff]", "", unescape(value)).casefold()
    if value.startswith("[") and value.endswith("]") and value[1:-1] in PLACEHOLDERS | {""}:
        return value[1:-1]
    return value


def decode(raw):
    try:
        return raw.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    except UnicodeDecodeError:
        raise ValueError("请使用 UTF-8 编码的 Markdown 周报。") from None


def title(text):
    first = text.partition("\n")[0]
    match = re.fullmatch(r" {0,3}#[ \t]+([^｜|]+)[｜|](.+)周报[ \t]*", first)
    if not match or visible_value(match[2]) in PLACEHOLDERS | {""}:
        raise ValueError("标题格式应为 # 姓名｜项目名称周报，请填写项目名称。")
    return valid_name(match[1]), match[2].strip()


def structural_lines(text):
    """只接受模板需要的 Markdown 子集，避免把隐藏在其他块中的源码当作表格。"""
    lines = []
    comment = False
    for n, line in enumerate(text.split("\n"), 1):
        s = line.strip()
        where = f"第 {n} 行"
        if not s:
            lines.append("")
            continue
        if comment or s.startswith("<!--"):
            if comment and s.startswith(("##", "|")):
                raise ValueError(f"{where}的标题或表格位于 HTML 注释内，请移出注释。")
            _, closed, tail = s.partition("-->")
            if closed and tail.strip():
                raise ValueError(f"{where}请将注释与正文分行书写。")
            comment = not closed
            lines.append("")
            continue
        if re.match(r"^(?:\x60{3,}|~{3,})", s):
            raise ValueError(f"{where}存在代码围栏，请移除围栏并保留可见的两张表。")
        if line.expandtabs(4).startswith("    ") or not line.lstrip(" ").startswith(s):
            raise ValueError(f"{where}缩进可能形成代码块，请将标题和表格顶格书写。")
        clean = re.sub(r"<!--.*?-->", "", s)
        if "<!--" in clean:
            raise ValueError(f"{where}请把跨行 HTML 注释放在独立行中。")
        if re.match(r"^<(?:[!?/]|[a-zA-Z][\w-]*(?:\s|/?>))", s):
            raise ValueError(f"{where}请去掉包裹正文的 HTML 块，使用 Markdown 模板。")
        lines.append(s)
    if comment:
        raise ValueError("HTML 注释未闭合，请检查周报。")
    return lines


def parse_table(lines, first, end, index):
    label = LABELS[index]
    header = HEADERS[index]
    rows = [(n, lines[n]) for n in range(first, end) if lines[n].startswith("|")]
    if (
        len(rows) < 3
        or cells(rows[0][1]) != header
        or any(lines[first : rows[0][0]])
        or not all(row.endswith("|") for _, row in rows)
        or rows[-1][0] - rows[0][0] + 1 != len(rows)
    ):
        raise ValueError(f"请核对“{label}”的四列表头，标题下紧接一张连续的表，至少填写一项。")
    rule = cells(rows[1][1])
    if len(rule) != 4 or not all(re.fullmatch(r":?-+:?", s) for s in rule):
        raise ValueError(f"请检查“{label}”表头下方的分隔行。")
    after = rows[-1][0] + 1
    if after < end and lines[after] and not lines[after].startswith(">"):
        raise ValueError(f"请在“{label}”表格与下方说明之间留一个空行。")
    table = []
    for n, line in rows[2:]:
        fields = cells(line)
        if len(fields) != 4 or not fields[0].isdigit():
            raise ValueError(f"第 {n + 1} 行应有序号和三项内容，正文中的竖线需转义。")
        for col, value in zip(header[1:], fields[1:]):
            if visible_value(value) in PLACEHOLDERS | {""}:
                raise ValueError(f"第 {n + 1} 行的“{col}”未填写，请本人补充或删除未使用的行。")
        table.append(fields)
    return table


def parse_report(raw, author, day):
    text = decode(raw)
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", text):
        raise ValueError("文件中存在异常控制字符，请检查原稿。")
    if any(m in text for m in MARKERS):
        raise ValueError("请本人替换模板占位符，并删除未使用的行或说明。")
    name, project = title(text)
    if name != valid_name(author):
        raise ValueError("周报署名与提交人不一致，请核实姓名。")
    lines = structural_lines(text)
    for line in lines:
        risk = re.fullmatch(r">\s*(?:可能的)?风险\s*[:：](.*)", line)
        if risk and visible_value(risk[1]) in PLACEHOLDERS | {""}:
            raise ValueError("请本人填写风险内容，或删除空白风险说明行。")
    sections = [i for i, s in enumerate(lines) if re.match(r"^##[ \t]+", s)]
    if len(sections) != 2 or any(s.startswith("|") for s in lines[: sections[0]]):
        raise ValueError("请按模板填写上周工作总结与本周工作计划两张表。")
    weeks = periods(day)
    tables = []
    for idx, start in enumerate(sections):
        label = LABELS[idx]
        match = re.fullmatch(
            r"##\s+" + label + r"\s*[（(](\d{2}\.\d{2})\s*[-–—~至]\s*(\d{2}\.\d{2})[）)]", lines[start]
        )
        if not match or f"{match[1]}–{match[2]}" != weeks[idx]:
            raise ValueError(f"请核对“{label}”的标题和日期，应为 {weeks[idx]}。")
        end = sections[1] if idx == 0 else len(lines)
        tables.append(parse_table(lines, start + 1, end, idx))
    return Report(raw, name, project, tables)


def summary(report, path, day):
    prev, current = periods(day)
    print(f"署名 {report.name}　项目 {report.project}　归档周一 {monday(day):%Y-%m-%d}")
    print(f"上周总结 {prev}（{len(report.tables[0])} 项）　本周计划 {current}（{len(report.tables[1])} 项）")
    print(f"归档路径 {path}")


def row_changes(old, new):
    """仅在每节序号唯一时统计。表格重排或重新编号时以全文差异为准。"""

    def by_number(report):
        return {(i, row[0]): row[1:] for i, rows in enumerate(report.tables) for row in rows}

    a, b = by_number(old), by_number(new)
    if len(a) != sum(map(len, old.tables)) or len(b) != sum(map(len, new.tables)):
        return None
    edited = sum(a[k] != b[k] for k in a.keys() & b.keys())
    return f"按版块和序号统计：新增 {len(b.keys() - a.keys())} 项，修改 {edited} 项，删除 {len(a.keys() - b.keys())} 项。"
