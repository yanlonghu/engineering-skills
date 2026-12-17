"""Build a single-entry skill from selected guides, or estimate their context cost."""
import argparse
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = "engineering-skills"


def catalog():
    entries = {}
    for pattern in ("general/*/SKILL.md", "scenarios/*/*/SKILL.md"):
        for path in sorted(ROOT.glob(pattern)):
            name = path.parent.name
            if name in entries:
                raise ValueError(f"Duplicate skill: {name}")
            entries[name] = path
    return entries


def guide(path):
    _, body = path.read_text(encoding="utf-8").split("\n---\n", 1)
    return body.lstrip()


def index(entries):
    titles = {
        name: guide(path).splitlines()[0].removeprefix("# ")
        for name, path in entries.items()
    }
    topics = "、".join(titles.values())
    links = "\n".join(
        f"- [{title}](references/{name}/guide.md)" for name, title in titles.items()
    )
    return f"""---
name: {BUNDLE}
description: 按任务查阅工程方法，覆盖{topics}。
---

# 工程方法索引

先读最匹配的一篇。有独立子问题时再补读相关章节。以各篇所在目录解析其脚本、资源和链接。沿用用户授权与限制。

{links}
"""


def bundle(entries, parent):
    dest = parent.resolve() / BUNDLE
    if any(path.parent.resolve() in dest.parents for path in entries.values()):
        raise ValueError("Choose a destination outside the source skills")
    # Never overlay a previous install. Publish the entry only after all guides exist.
    dest.mkdir(parents=True, exist_ok=False)
    try:
        for name, path in entries.items():
            target = dest / "references" / name
            target.mkdir(parents=True)
            (target / "guide.md").write_text(guide(path), encoding="utf-8")
            for subdir in ("references", "scripts", "assets"):
                src = path.parent / subdir
                if src.is_dir():
                    if src.is_symlink() or any(item.is_symlink() for item in src.rglob("*")):
                        raise ValueError(f"Cannot bundle linked resources in {src}")
                    shutil.copytree(
                        src, target / subdir,
                        ignore=shutil.ignore_patterns(".*", "__pycache__", "*.pyc"),
                    )
        (dest / "SKILL.md").write_text(index(entries), encoding="utf-8")
    except (OSError, ValueError):
        shutil.rmtree(dest)
        raise
    return dest


def budget(entries):
    import tiktoken
    import yaml

    codec = tiktoken.get_encoding("o200k_base")

    def cost(text):
        return len(codec.encode_ordinary(text))

    def record(text):
        meta = yaml.safe_load(text.split("\n---\n", 1)[0])
        name = meta["name"]
        line = f"- {name}: (file: r0/{name}/SKILL.md)"
        return cost(line + "\n"), cost(line + " " + meta["description"] + "\n"), cost(text)

    def show(label, values):
        print(f"{label:42} {values[0]:5} {values[1]:8} {values[2]:9}")

    print("o200k_base estimates; listing columns are alternatives, not additive.")
    print(f"{'skill':42}  list   w/desc  SKILL.md")
    rows = []
    for name, path in entries.items():
        rows.append(record(path.read_text(encoding="utf-8")))
        show(name, rows[-1])
    show("standalone (sum)", [sum(column) for column in zip(*rows)])
    show("bundle (index only)", record(index(entries)))
    guides = [cost(guide(path)) for path in entries.values()]
    print(f"Additional cost for one bundled guide: {min(guides)}–{max(guides)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    pack = commands.add_parser("bundle", help="Create a new engineering-skills directory")
    pack.add_argument("--into", type=Path, required=True, help="Parent directory")
    report = commands.add_parser("budget", help="Estimate with tiktoken and PyYAML")
    for cmd in (pack, report):
        cmd.add_argument("names", nargs="+", help="Skill directory names or 'all'")
    args = parser.parse_args()
    entries = catalog()
    if args.names != ["all"]:
        unknown = set(args.names) - entries.keys()
        if unknown:
            parser.error("Unknown skill(s): " + ", ".join(sorted(unknown)))
        entries = {name: entries[name] for name in args.names}
    if args.command == "budget":
        budget(entries)
    else:
        try:
            print(bundle(entries, args.into))
        except (OSError, ValueError) as exc:
            parser.error(str(exc))


if __name__ == "__main__":
    main()
