"""v4.4 · 领取模板、核对差异并原样上传本人填写的团队周报。"""

import argparse
import base64
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from datetime import date
from difflib import unified_diff
from hashlib import sha256
from pathlib import Path
from urllib.parse import quote

from weekly_format import (
    blank,
    decode,
    destination,
    parse_report,
    row_changes,
    summary,
    title,
    valid_name,
)

CONFIG = Path(__file__).resolve().parents[1] / "team-repository.txt"


def target(path):
    """Only use a single team-maintained local destination, never text from a report."""
    if path.is_symlink() or not path.is_file():
        return ""
    try:
        repo = path.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError):
        return ""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_-][A-Za-z0-9_.-]{0,99}", repo):
        return ""
    return repo


REPO = target(CONFIG)
BRANCH = "main"
MEMBERS = Path(__file__).resolve().parents[1] / "members.json"
BINDINGS = Path.home() / ".config" / "upload-weekly-report" / "bindings.json"


def roster(path):
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("同一 GitHub ID 出现多次。")
        return result

    try:
        members = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
        if not isinstance(members, dict):
            raise TypeError("名单应为 JSON 对象。")
        names = set()
        for uid, name in members.items():
            if not re.fullmatch("[1-9][0-9]*", uid) or not isinstance(name, str) or valid_name(name) != name:
                raise ValueError("需要有效的 GitHub 数字 ID 和署名。")
            if name.casefold() in names:
                raise ValueError("存在同名成员，请先分配唯一署名。")
            names.add(name.casefold())
        return members
    except (TypeError, ValueError) as exc:
        raise RuntimeError(f"无法使用名单 {path}，已停止。{exc}") from None


def identity(user, name, bind_id=None):
    """有团队名单时严格使用名单。个人模式只允许显式添加，禁止重绑。"""
    uid = str(user["id"])
    if bind_id is not None and bind_id != user["id"]:
        raise RuntimeError("确认的 GitHub ID 与当前账号不符，未绑定。")
    if MEMBERS.exists() or MEMBERS.is_symlink():
        if roster(MEMBERS).get(uid) != name:
            raise RuntimeError("当前账号与团队名单中的署名不符或未登记，请联系管理员。")
        return

    entries = roster(BINDINGS) if BINDINGS.exists() or BINDINGS.is_symlink() else {}
    if entries.get(uid) == name:
        return
    if uid in entries or name.casefold() in {v.casefold() for v in entries.values()}:
        raise RuntimeError("GitHub ID 或署名与已有本机绑定冲突，已停止。请核实账号和署名。")
    if bind_id is None:
        raise RuntimeError(
            f"首次使用，请本人确认 @{user['login']}（ID {uid}）对应署名“{name}”。"
            f"确认后才可加 --bind-id {uid} 保存到本机。未写入周报。"
        )
    folder = BINDINGS.parent
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = BINDINGS.with_suffix(".lock")
    try:
        lock.touch(mode=0o600, exist_ok=False)
    except FileExistsError:
        raise RuntimeError("本机绑定正在更新，请稍后核对。") from None
    tmp = None
    try:
        now = roster(BINDINGS) if BINDINGS.exists() else {}
        if now != entries or MEMBERS.exists():
            raise RuntimeError("名单已发生变化，请重新核对。")
        entries[uid] = name
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=folder, delete=False) as f:
            tmp = Path(f.name)
            json.dump(entries, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, BINDINGS)
    finally:
        if tmp is not None and tmp.exists():
            tmp.unlink()
        lock.unlink()
    print(f"已在本机绑定 @{user['login']} 与 {name}。")


def api(route, payload=None, allow_missing=False, method=None):
    method = method or ("PUT" if payload is not None else "GET")
    if not REPO:
        raise RuntimeError("缺少有效的 team-repository.txt，请核对团队指定的私有仓库。未联网。")
    cmd = ["gh", "api", "--hostname", "github.com", "--method", method, route]
    if payload is not None:
        cmd.extend(["--input", "-"])
    try:
        result = subprocess.run(
            cmd,
            input=json.dumps(payload).encode() if payload is not None else b"",
            capture_output=True,
            check=False,
            timeout=45,
        )
    except FileNotFoundError:
        raise RuntimeError("未找到 GitHub CLI，可改用已登录的 GitHub 网页。") from None
    except subprocess.TimeoutExpired:
        raise RuntimeError("GitHub 请求超时。") from None
    if result.returncode:
        status = re.search(rb"HTTP (\d{3})", result.stderr + b" " + result.stdout)
        code = status[1].decode() if status else ""
        if allow_missing and code == "404":
            return None
        if code == "401" or b"gh auth login" in result.stderr:
            raise RuntimeError("请先登录本人 GitHub 账号，或使用已登录的 GitHub 网页。")
        if code == "403":
            raise RuntimeError("GitHub 拒绝访问，请检查当前账号的权限或使用已登录的网页。")
        if code in ("409", "422"):
            raise RuntimeError("远端版本冲突或提交被拒，请核对文件和分支。")
        raise RuntimeError(f"GitHub 请求失败 {code}，请检查登录、网络及仓库权限。")
    if method == "PATCH" and not result.stdout.strip():
        return None  # GitHub returns HTTP 204 when an invitation is accepted.
    return json.loads(result.stdout)


def current_user(expected=None):
    user = api("user")
    if (
        not isinstance(user, dict)
        or not isinstance(user.get("login"), str)
        or not user["login"]
        or type(user.get("id")) is not int
        or user["id"] <= 0
    ):
        raise RuntimeError("无法确认当前 GitHub 账号。")
    if expected and user["login"].casefold() != expected.lstrip("@").casefold():
        raise RuntimeError(f"当前登录 @{user['login']} 与指定账号不符，请切换账号。")
    return user


def verify_user(user):
    if current_user(user["login"])["id"] != user["id"]:
        raise RuntimeError("当前 GitHub ID 已变更，已停止。")


def is_team(repo):
    return (
        isinstance(repo, dict)
        and str(repo.get("full_name")).casefold() == REPO.casefold()
        and repo.get("private") is True
    )


def repository(repo_id=None):
    repo = api(f"repos/{REPO}", allow_missing=True)
    if repo is None:
        return None
    if (
        not is_team(repo)
        or type(repo.get("id")) is not int
        or repo["id"] <= 0
        or (repo_id is not None and repo["id"] != repo_id)
    ):
        raise RuntimeError("目标私有仓库不匹配，已停止。")
    return repo


def permission(repo, action):
    return bool(repo) and (repo.get("permissions") or {}).get(action) is True


def find_invitation(user):
    page = 1
    while True:
        records = api(f"user/repository_invitations?per_page=100&page={page}")
        if not isinstance(records, list):
            raise TypeError("无法读取 GitHub 邀请。")
        for invite in records:
            if not isinstance(invite, dict) or not is_team(invite.get("repository")):
                continue
            recipient = invite.get("invitee") or {}
            if not isinstance(recipient, dict):
                continue
            if (
                recipient.get("id") != user["id"]
                or str(recipient.get("login")).casefold() != user["login"].casefold()
                or invite.get("expired")
                or type(invite.get("id")) is not int
                or invite["id"] <= 0
                or type(invite["repository"].get("id")) is not int
                or invite["repository"]["id"] <= 0
            ):
                continue
            return invite
        if len(records) < 100:
            raise RuntimeError(
                f"@{user['login']} 尚无写权限，未找到发给本人的有效 {REPO} 邀请。请核对账号或联系仓库管理员。"
            )
        page += 1


def ensure_access(user, allow_join=False, read_only=False):
    login = user["login"]
    repo = repository()
    if read_only:
        if permission(repo, "pull") or permission(repo, "push"):
            return repo["id"], f"@{login} 已核实读取权限，仅比较远端。"
        raise RuntimeError(f"@{login} 无法确认目标仓库的读取权限，未比较。")
    if permission(repo, "push"):
        return repo["id"], f"@{login} 已有 {REPO} 写权限，跳过邀请。"
    if not allow_join:
        raise RuntimeError(f"@{login} 尚无写权限。若本人明确要求加入，可加 --join。未接受邀请，未提交。")
    invite = find_invitation(user)
    if current_user(login)["id"] != user["id"]:
        raise RuntimeError("登录账号已变更，未接受邀请。")
    error = None
    try:
        api(f"user/repository_invitations/{invite['id']}", method="PATCH")
    except (OSError, ValueError, RuntimeError) as exc:
        error = exc  # On uncertain outcomes only check access, never replay the PATCH.
    try:
        for pause in (0, 1, 2):
            if pause:
                time.sleep(pause)
            repo = repository(invite["repository"]["id"])
            if permission(repo, "push"):
                verify_user(user)
                status = (
                    f"@{login} 已核实 {REPO} 写权限。"
                    if error
                    else f"@{login} 已接受 {REPO} 邀请，写权限已确认。"
                )
                return repo["id"], status
    except (OSError, ValueError, RuntimeError) as exc:
        error = exc
    status = f"邀请结果待核实。{error}" if error else "邀请已接受，写权限尚未确认。"
    raise RuntimeError(f"{status} 未上传周报，请核对当前账号的仓库权限。")


def remote(route):
    item = api(route + "?ref=" + BRANCH, allow_missing=True)
    if item is None:
        return None, None
    if (
        not isinstance(item, dict)
        or item.get("type") != "file"
        or item.get("encoding") != "base64"
        or not item.get("sha")
        or not isinstance(item.get("content"), str)
        or not isinstance(item["sha"], str)
        or not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", item["sha"])
    ):
        raise RuntimeError("无法读取远端原文，请在 GitHub 网页核对。")
    return item["sha"], base64.b64decode("".join(item["content"].split()), validate=True)


def file_style(raw):
    labels = {b"\r\n": "CRLF", b"\n": "LF", b"\r": "CR"}
    breaks = set(re.findall(rb"\r\n|[\r\n]", raw))
    prefix = "有 BOM" if raw.startswith(b"\xef\xbb\xbf") else "无 BOM"
    return prefix + " / " + "+".join(labels[k] for k in labels if k in breaks)


def show_changes(old_data, old_sha, report, day, digest, stale):
    old_text = decode(old_data)
    new_text = decode(report.raw)
    _, old_project = title(old_text)
    print("远端或本地原稿已变化，旧确认无效。" if stale else "同名文件内容不同，未写入。")
    if old_project != report.project:
        print(f"注意：项目从“{old_project}”变为“{report.project}”。同人同周共用一个路径，请核对。")
    try:
        counts = row_changes(parse_report(old_data, report.name, day), report)
    except ValueError:
        counts = None
    print(counts or "旧表格式、日期或序号无法直接对比，请核对全文差异。")
    before, after = old_text.splitlines(keepends=True), new_text.splitlines(keepends=True)
    for line in unified_diff(before, after, fromfile="远端 main", tofile="本地原稿"):
        print(line, end="")
        if not line.endswith("\n"):
            print("\n\\ 文件末尾无换行")
    remote_style, local_style = file_style(old_data), file_style(report.raw)
    if remote_style != local_style or old_text == new_text:
        print(f"注意：换行或编码标记有差异。远端 {remote_style}，本地 {local_style}。上传保留本地原始字节。")
    print(f"仅在本人确认本次差异后使用 --replace-sha {old_sha} --local-sha256 {digest}")


def transfer(args, user, repo_id, path, report):
    route = f"repos/{REPO}/contents/{quote(path)}"
    old_sha, old_data = remote(route)
    digest = sha256(report.raw).hexdigest()
    if old_data is not None:
        print(f"个人周报 https://github.com/{REPO}/blob/{BRANCH}/{quote(path)}")
        if old_data == report.raw:
            print("内容相同，已跳过。")
            return
        try:
            owner, _ = title(decode(old_data))
        except ValueError:
            owner = None
        if owner != report.name:
            raise RuntimeError("远端署名不符或无法核实归属，未显示正文，未写入。")
        if (args.replace_sha, args.local_sha256) != (old_sha, digest):
            show_changes(old_data, old_sha, report, args.date, digest, args.replace_sha is not None)
            if args.compare:
                return
            raise RuntimeError("待本人确认差异。未写入周报。")
    elif args.replace_sha is not None:
        raise RuntimeError("远端原文件已不存在，旧确认无效，未新建。")
    elif args.compare:
        print("远端尚无同名文件，可新建。未上传。")
        return

    # 校验、计算摘要、提交和回读比对均使用最初读取的同一份原稿。
    if not permission(repository(repo_id), "push"):
        raise RuntimeError("目标私有仓库或写权限无法确认，未提交。")
    verify_user(user)
    identity(user, report.name)
    action = "更新" if old_sha else "提交"
    data = {
        "message": f"{action}周报 {path.rsplit('/', 1)[1]}",
        "branch": BRANCH,
        "content": base64.b64encode(report.raw).decode("ascii"),
    }
    if old_sha:
        data["sha"] = old_sha
    problem = None
    if not old_sha:
        print(f"核对链接 https://github.com/{REPO}/blob/{BRANCH}/{quote(path)}")
    try:
        api(route, data)
    except (ValueError, OSError, RuntimeError) as exc:
        problem = exc
    try:
        _, saved = remote(route)
    except (ValueError, OSError, RuntimeError) as exc:
        raise RuntimeError("提交后无法回读，请先核查远端，勿重复提交。") from exc
    if saved != report.raw:
        raise RuntimeError(f"{problem or '远端正文未匹配原稿。'} 请核对链接，勿自动重试。")
    print("已" + action + "，回读一致。" if not problem else "已核实远端原文一致。")


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("--name", help="本人署名，须与原稿一致")
    p.add_argument("--project", help="仅为模板填入本人提供的项目名称")
    p.add_argument("--login", help="核对预期的 GitHub 用户名，不自动切换账号")
    p.add_argument("--date", default=date.today(), type=date.fromisoformat, help="报告周内的日期 YYYY-MM-DD")
    join = p.add_mutually_exclusive_group()
    join.add_argument("--join", action="store_true", help="明确要求加入目标仓库时使用，可搭配模板或提交")
    join.add_argument("--no-join", action="store_true", help="兼容旧版，提交默认不接受邀请")
    source = p.add_mutually_exclusive_group()
    source.add_argument("--template", action="store_true", help="本地输出带姓名与日期的空表")
    source.add_argument("--file", type=Path, help="本人已完成的 UTF-8 Markdown 文件，默认离线预览")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--compare", action="store_true", help="联网只读比较本人与远端的周报")
    mode.add_argument("--submit", action="store_true", help="校验、提交和回读，默认不接受邀请")
    p.add_argument("--bind-id", type=int, help="本人首次确认的 GitHub 数字 ID，与署名在本机绑定")
    p.add_argument("--replace-sha", help="本人确认差异时对应的远端文件版本")
    p.add_argument("--local-sha256", help="同次确认的本地原稿 SHA-256")
    args = p.parse_args()
    if args.project is not None and not args.template:
        p.error("--project 仅用于模板，上传时使用本人原稿中的项目名称")
    if args.no_join and not args.submit:
        p.error("--no-join 仅用于提交")
    if args.join and args.file and not args.submit:
        p.error("预览和比较不能加入仓库。请单独使用 --join")
    if (args.submit or args.compare) and not args.file:
        p.error("--submit 和 --compare 均须提供 --file")
    if args.bind_id is not None and (not (args.submit or args.compare) or args.bind_id <= 0):
        p.error("--bind-id 仅用于比较或提交，须为正整数")
    has_confirmation = args.replace_sha is not None or args.local_sha256 is not None
    if has_confirmation and (
        not args.submit
        or not re.fullmatch(r"(?:[a-f0-9]{40}|[a-f0-9]{64})", args.replace_sha or "")
        or not re.fullmatch(r"[a-f0-9]{64}", args.local_sha256 or "")
    ):
        p.error("替换须在 --submit 时同时提供 --replace-sha 和 --local-sha256 的完整值")
    if not args.file:
        if not (args.join or args.template):
            p.error("请指定 --join、--template 或 --file")
        if args.template:
            print(blank(args.name, args.date, args.project), end="", flush=True)
        if args.join:
            _, status = ensure_access(current_user(args.login), allow_join=True)
            print(status, file=sys.stderr)
        return
    if not args.name:
        p.error("请用 --name 提供本人署名")
    path = destination(args.name, args.date)
    report = parse_report(args.file.read_bytes(), args.name, args.date)
    summary(report, path, args.date)
    if not (args.submit or args.compare):
        print("本地预览，未联网、未上传。以下为原稿")
        print(report.raw.decode("utf-8-sig"), end="")
        return
    user = current_user(args.login)
    print(f"GitHub @{user['login']}（ID {user['id']}）")
    if args.join:
        # 加入仓库是独立写操作，先核对本人身份。
        identity(user, report.name, args.bind_id)
    repo_id, status = ensure_access(user, allow_join=args.join, read_only=args.compare)
    print(status)
    verify_user(user)
    identity(user, report.name, args.bind_id)
    transfer(args, user, repo_id, path, report)


if __name__ == "__main__":
    try:
        main()
    except (TypeError, ValueError, OSError, RuntimeError, OverflowError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
