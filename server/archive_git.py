"""Publish generated reading notes from a dedicated working tree."""

import json
import os
from pathlib import Path
import re
import subprocess
from urllib.parse import quote

GITHUB = re.compile(
    r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)"
    r"([A-Za-z0-9-]+)/([A-Za-z0-9._-]+)"
)
BOOK = re.compile(r"Books/[^/\\\x00-\x1f]+--[0-9a-f]{6,64}")
NOTE = re.compile(BOOK.pattern + r"/[^./\\\x00-\x1f][^/\\\x00-\x1f]*\.md")
LEGACY = re.compile(r"([0-9a-f]{64})\.md")
THREAD = re.compile(rb"<!-- deepread:thread ([0-9a-f]{64}) -->")
BEGIN = b"<!-- deepread:begin -->"
END = b"<!-- deepread:end -->"


def _run(repo, *command, accepted=(0,)):
    env = os.environ.copy()
    # All commands must operate on this checkout, including each agent's index.
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR",
                "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES"):
        env.pop(key, None)
    env.update(GIT_TERMINAL_PROMPT="0", GH_PROMPT_DISABLED="1", LC_ALL="C")
    try:
        result = subprocess.run(command, cwd=repo, env=env, capture_output=True,
                                timeout=45, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(f"{command[0]} 不可用或超时，请检查安装和登录状态。") from exc
    if result.returncode not in accepted:
        # Raw Git diagnostics can contain credential-bearing URLs.
        raise RuntimeError(f"{command[0]} 操作未完成，请在专用归档目录检查仓库状态和访问权限。")
    return result


def _git(repo, *args, accepted=(0,)):
    return _run(repo, "git", "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgSign=false",
                "-c", "push.followTags=false", "-c", "remote.origin.mirror=false",
                "--literal-pathspecs", *args, accepted=accepted)


def _private_github(repo, url):
    match = GITHUB.fullmatch(url)
    if not match:
        raise ValueError("归档地址必须指向 github.com 上的专用私有仓库。")
    owner, name = match.groups()
    name = name.removesuffix(".git")
    if name in ("", ".", ".."):
        raise ValueError("GitHub 仓库名无效。")
    full_name = f"{owner}/{name}"
    result = _run(repo, "gh", "api", "--hostname", "github.com", f"repos/{full_name}",
                  "--jq", "{private: .private, visibility: .visibility, full_name: .full_name}")
    try:
        metadata = json.loads(result.stdout)
    except ValueError:
        raise RuntimeError("无法验证 GitHub 仓库可见性。") from None
    if (not isinstance(metadata, dict) or metadata.get("private") is not True
            or metadata.get("visibility") != "private"
            or str(metadata.get("full_name")).lower() != full_name.lower()):
        raise ValueError("GitHub 未确认该仓库为私有，请检查归档仓库设置。")
    return full_name


def _verified_origin(repo, verify):
    fetch_urls = _git(repo, "remote", "get-url", "--all", "origin").stdout.decode().splitlines()
    push_urls = _git(repo, "remote", "get-url", "--push", "--all", "origin").stdout.decode().splitlines()
    if len(fetch_urls) != 1 or push_urls != fetch_urls:
        raise ValueError("归档需要唯一、相同的拉取和推送地址。")
    return verify(repo, fetch_urls[0])


def _transfer(repo, verify, *args):
    _verified_origin(repo, verify)
    return _git(repo, *args)


def _github_at_head(repo, ref, head):
    """Skip redundant Git transfers only for an exact, private GitHub ref match."""
    name = _verified_origin(repo, _private_github)
    endpoint = f"repos/{name}/git/ref/{quote(ref.removeprefix('refs/'), safe='/')}"
    try:
        result = _run(repo, "gh", "api", "--hostname", "github.com", endpoint,
                      "--jq", "{ref: .ref, type: .object.type, sha: .object.sha}")
        return json.loads(result.stdout) == {"ref": ref, "type": "commit", "sha": head}
    except (RuntimeError, ValueError):
        # A new/empty repository, a missing branch or an API outage must still
        # go through the normal branch discovery and fast-forward checks.
        return False


def note_key(path, content):
    """Return the archived thread digest, or None for an unmanaged file."""
    if not NOTE.fullmatch(path):
        return None
    legacy = LEGACY.fullmatch(path.rsplit("/", 1)[1])
    lines = content.splitlines()
    if lines.count(BEGIN) != 1 or lines.count(END) != 1:
        return None
    start, end = lines.index(BEGIN), lines.index(END)
    if start >= end:
        return None
    markers = [i for i, line in enumerate(lines) if line.startswith(b"<!-- deepread:thread")]
    if not markers and legacy:
        return legacy[1]
    if len(markers) != 1 or not start < markers[0] < end:
        return None
    match = THREAD.fullmatch(lines[markers[0]])
    if not match:
        return None
    key = match[1].decode("ascii")
    return key if not legacy or legacy[1] == key else None


def _files(raw):
    return [os.fsdecode(item) for item in raw.split(b"\0") if item]


def _blob_managed(repo, commit, path):
    entry = _git(repo, "ls-tree", "-z", commit, "--", path).stdout
    if not entry or not entry.startswith((b"100644 blob ", b"100755 blob ")):
        return False
    return note_key(path, _git(repo, "show", f"{commit}:{path}").stdout) is not None


def _changed_notes(repo, head):
    entries = _git(repo, "status", "--porcelain=v1", "-z", "--no-renames",
                   "--untracked-files=all", "--ignored", "--", "Books").stdout
    changed = []
    for entry in _files(entries):
        path = entry[3:]
        if not NOTE.fullmatch(path):
            continue
        workfile = repo / path
        if workfile.is_symlink() or workfile.resolve() != workfile:
            continue
        if workfile.is_file():
            if note_key(path, workfile.read_bytes()):
                # A rename must never publish just the deletion of the old path.
                if entry.startswith("!! "):
                    raise ValueError("Git 忽略了深读笔记，请检查归档仓库的忽略规则。")
                changed.append(path)
        elif not workfile.exists() and head and _blob_managed(repo, head, path):
            changed.append(path)
    return changed


def _validate_outgoing(repo, head, remote):
    revisions = [head] + (["^" + remote] if remote else [])
    commits = _git(repo, "rev-list", "--reverse", *revisions).stdout.decode().splitlines()
    for commit in commits:
        parent_line = _git(repo, "rev-list", "--parents", "-n", "1", commit).stdout.decode().split()
        parents = parent_line[1:]
        # Side branches are checked independently by rev-list. Compare merge results
        # only to the first parent so an operator can resolve divergence manually.
        change_args = [parents[0], commit] if parents else ["--root", commit]
        paths = _files(_git(repo, "diff-tree", "--no-renames", "--no-commit-id", "-r", "-z",
                            "--name-only", *change_args).stdout)
        for path in paths:
            if not NOTE.fullmatch(path):
                raise ValueError("待推送提交含深读以外的文件，已保留在本地。请整理专用归档分支。")
            entry = _git(repo, "ls-tree", "-z", commit, "--", path).stdout
            source = commit if entry else (parents[0] if parents else None)
            if source is None or not _blob_managed(repo, source, path):
                raise ValueError("待推送文件缺少深读标记，已保留在本地。")


def _head(repo):
    result = _git(repo, "rev-parse", "--verify", "--quiet", "HEAD", accepted=(0, 1))
    return result.stdout.decode().strip() if result.returncode == 0 else None


def sync(repo: Path, *, verify_origin=None, prepare=None) -> None:
    """Fetch, fast-forward and publish only managed Markdown in this checkout.

    An optional prepare callback can migrate notes after fast-forward, before publishing.
    Tests may supply a verifier for a disposable local bare remote. Production
    always checks the private GitHub repository before each network operation.
    """
    repo = Path(repo).resolve()
    verify = _private_github if verify_origin is None else verify_origin
    root = _git(repo, "rev-parse", "--show-toplevel").stdout.decode().strip()
    if Path(root).resolve() != repo:
        raise ValueError("请使用独立归档仓库根目录。")
    branch_result = _git(repo, "symbolic-ref", "--quiet", "--short", "HEAD", accepted=(0, 1))
    branch = branch_result.stdout.decode().strip()
    if not branch:
        raise ValueError("归档目录需要签出普通分支。")
    if _git(repo, "ls-files", "--unmerged", "-z").stdout:
        raise ValueError("归档目录有尚未解决的 Git 冲突。")
    ref = "refs/heads/" + branch
    head = _head(repo)
    if head and verify_origin is None and _github_at_head(repo, ref, head):
        remote = head
    else:
        remote_refs = _transfer(repo, verify, "ls-remote", "--heads", "origin").stdout.decode().splitlines()
        branches = {line.split("\t", 1)[1] for line in remote_refs}
        remote = None
        if ref in branches:
            _transfer(repo, verify, "fetch", "--no-tags", "--no-recurse-submodules", "--refmap=",
                      "origin", ref)
            remote = _git(repo, "rev-parse", "--verify", "FETCH_HEAD").stdout.decode().strip()
        elif branches:
            raise ValueError("远端分支与本地归档分支不同，请检查签出的分支。")
    if remote and head != remote:
        local_ahead = head and _git(repo, "merge-base", "--is-ancestor", remote, head,
                                    accepted=(0, 1)).returncode == 0
        if not local_ahead:
            if head and _git(repo, "merge-base", "--is-ancestor", head, remote,
                             accepted=(0, 1)).returncode:
                raise ValueError("归档分支已分叉。本地和远端提交均已保留，请先合并后再同步。")
            if head is None:
                raise ValueError("远端已有历史。请从该仓库克隆专用目录后重新同步。")
            # Fast-forward refuses to overwrite conflicting uncommitted edits.
            result = _git(repo, "merge", "--ff-only", remote, accepted=(0, 1, 128))
            if result.returncode:
                raise ValueError("远端更改与本地编辑冲突。请保留手记并完成合并后再同步。")
            head = remote
    if head and head != remote:
        _validate_outgoing(repo, head, remote)
    if prepare is not None:
        prepare()
    changed = _changed_notes(repo, head)
    if changed:
        # Intent-to-add registers new paths only. commit --only leaves unrelated
        # pre-staged entries out of the commit and preserves their staged state.
        new_files = [path for path in changed if (repo / path).is_file() and
                     not _git(repo, "ls-files", "--", path).stdout]
        if new_files:
            _git(repo, "add", "-N", "--", *new_files)
        _git(repo, "-c", "user.name=KOReader DeepRead", "-c", "user.email=deepread@localhost",
             "commit", "--only", "-m", "同步划线深读笔记", "--", *changed)
        head = _head(repo)
    if head and head != remote:
        _validate_outgoing(repo, head, remote)
        # Push the immutable reviewed object, even if a concurrent user changes HEAD.
        _transfer(repo, verify, "push", "--no-verify", "--recurse-submodules=no",
                  "origin", f"{head}:{ref}")
