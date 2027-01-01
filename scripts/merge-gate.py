#!/usr/bin/env python3
"""Antigravity PreToolUse hook: early-warning push guard and Lane A merge gate.

Best-effort only: it parses shell text, so it cannot catch every way to push or
merge. GitHub branch protection on main/master is the real control.

This file is the single source of truth for Lane A limits and sensitive paths.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import stat
import subprocess
import sys
from pathlib import Path

MAX_LANE_A_FILES = 5
MAX_LANE_A_LINES = 250
PROTECTED_BRANCHES = {"main", "master"}
GUARDRAIL_PATH_PATTERNS = (
    r"(^|/)hooks\.json$",
    r"(^|/)merge-gate\.py$",
    r"(^|/)stop-check\.py$",
    r"(^|/)scripts/check\.sh$",
    r"(^|/)\.github/workflows/",
)
SENSITIVE_PATH_PATTERNS = (
    r"(^|/)auth(/|$|\.)",
    r"(^|/)security(/|$|\.)",
    r"(^|/)billing(/|$|\.)",
    r"(^|/)payments?(/|$|\.)",
    r"(^|/)migrations?(/|$)",
    r"(^|/)schema\.",
    r"(^|/)infra(/|$)",
    r"(^|/)terraform(/|$)",
    *GUARDRAIL_PATH_PATTERNS,
)
UI_PATH_RE = re.compile(r"\.(?:html?|css|scss|sass|less|jsx|tsx|vue|svelte|m?js)$", re.IGNORECASE)
UI_IGNORE_RE = re.compile(r"(?:^|/)(?:tests?/|__tests__/|test_[^/]*$)|(?:\.(?:test|spec|config)\.[^/]+$)", re.IGNORECASE)
ISSUE_CLOSE_RE = re.compile(
    r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s+(?:[\w.-]+/[\w.-]+)?#\d+\b",
    re.IGNORECASE,
)
RAW_PR_CREATE_PATH_RE = re.compile(r"(?:^/?|https?://[^\s/]+/)repos/[^/\s]+/[^/\s]+/pulls/?(?:\?.*)?$")
DEFAULT_RELEASE_LABELS = {"enhancement", "bug", "documentation", "dependencies", "ignore-for-release"}
SECRET_FILE_RE = re.compile(
    r"(^|/)\.env(\.(?!example$|template$|sample$)[^/\s]+)?$"
    r"|(^|/)\.(ssh|aws|gnupg)(/|$)"
    r"|(^|/)\.config/gcloud(/|$)"
    r"|(^|/)(id_rsa|id_ed25519)(\.pub)?$"
    r"|\.(pem|key|p12|pfx)$"
    r"|\.tfstate(\.[^/\s]+)?$"
    r"|\.tfvars(\.json)?$"
    r"|(^|/)(?!.*(?:example|template|sample|schema|mock|fixture))[^/]*(?:service[-_]?account|sa[-_]?key|credentials)[^/]*\.json$",
    re.IGNORECASE,
)
SHELL_READ_CMDS = {
    "cat", "head", "tail", "less", "more", "sed", "awk", "grep", "rg", "source", ".",
    "base64", "cp", "dd", "mv", "tee", "strings", "xxd", "od",
    "python", "python3", "node", "ruby", "perl", "jq", "yq", "curl", "wget",
}
SHELL_BINARIES = {"sh", "bash", "zsh", "dash"}
SHELL_WRAPPERS = {"env", "command", "sudo", "nice", "nohup", "time", "xargs", *SHELL_BINARIES}
WRAPPER_VALUE_FLAGS = {"-u", "--unset", "-C", "--chdir", "-g", "-p", "-n", "--adjustment", "-I", "-L", "-P"}
MAX_BODY_FILE_BYTES = 262_144
RECEIPT = Path(".git") / "agy-verify-receipt.json"


def emit(decision: str, reason: str | None = None) -> None:
    payload = {"decision": decision}
    if reason:
        payload["reason"] = reason
    sys.stdout.write(json.dumps(payload))
    sys.exit(0)


def git(cwd: str, *args: str) -> str:
    proc = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=False)
    return proc.stdout.strip() if proc.returncode == 0 else ""


def segments(cmd: str) -> list[list[str]]:
    """Split a shell line into simple commands, flattening quotes and `sh -c`."""
    flat = cmd.replace('"', " ").replace("'", " ")
    parts = re.split(r";|&&|\|\||\||\n|\$\(|`", flat)
    out = []
    for part in parts:
        part = part.replace("(", " ").replace(")", " ")
        try:
            tokens = shlex.split(part)
        except ValueError:
            tokens = part.split()
        if tokens:
            out.append(tokens)
    return out


SHELL_VALUE_FLAGS = {"-o", "-O", "--rcfile", "--init-file"}


def _extract_substitutions(cmd: str) -> list[str]:
    """Extract inner command text from `$(...)` and backtick substitutions."""
    found: list[str] = []
    i = 0
    n = len(cmd)
    while i < n:
        ch = cmd[i]
        if ch == "\\":
            i += 2
            continue
        if ch == "`":
            end = cmd.find("`", i + 1)
            if end != -1:
                found.append(cmd[i + 1 : end])
                i = end + 1
                continue
        elif ch == "$" and i + 1 < n and cmd[i + 1] == "(":
            depth = 1
            j = i + 2
            while j < n and depth > 0:
                if cmd[j] == "\\":
                    j += 2
                    continue
                if cmd[j] == "(":
                    depth += 1
                elif cmd[j] == ")":
                    depth -= 1
                j += 1
            if depth == 0:
                found.append(cmd[i + 2 : j - 1])
                i = j
                continue
        i += 1
    return found


def shell_commands(cmd: str, depth: int = 0) -> list[list[str]]:
    """Split a shell command line into argv lists, preserving quotes and expanding wrappers/substitutions."""
    try:
        lex = shlex.shlex(cmd, posix=True, punctuation_chars=";|&\n()`")
        lex.whitespace = " \t\r"
        lex.whitespace_split = True
        toks = list(lex)
    except ValueError:
        return segments(cmd)
    cmds, cur = [], []
    for tok in toks:
        if tok and set(tok) <= {";", "|", "&", "\n", "(", ")", "`"}:
            if cur:
                cmds.append(cur)
                cur = []
        else:
            cur.append(tok)
    if cur:
        cmds.append(cur)
    if depth >= 4:
        return cmds
    out: list[list[str]] = []
    for inner in _extract_substitutions(cmd):
        out.extend(shell_commands(inner, depth + 1))
    non_shell_wrappers = SHELL_WRAPPERS - SHELL_BINARIES
    for tokens in cmds:
        i = 0
        while i < len(tokens):
            if re.match(r"^[A-Za-z_]\w*=.*$", tokens[i]):
                i += 1
                continue
            if os.path.basename(tokens[i]) in non_shell_wrappers:
                i += 1
                while i < len(tokens) and tokens[i].startswith("-"):
                    i += 2 if tokens[i] in WRAPPER_VALUE_FLAGS else 1
                continue
            break
        if i < len(tokens) and os.path.basename(tokens[i]) in SHELL_BINARIES:
            j = i + 1
            while j < len(tokens) and tokens[j].startswith("-"):
                flag = tokens[j]
                if flag in SHELL_VALUE_FLAGS:
                    j += 2
                    continue
                if flag == "-c" or (not flag.startswith("--") and "c" in flag[1:]):
                    if j + 1 < len(tokens):
                        out.extend(shell_commands(tokens[j + 1], depth + 1))
                    break
                j += 1
        out.append(tokens)
    return out


def git_subcommand(tokens: list[str], cwd: str) -> tuple[str, list[str], str] | None:
    """Return (subcommand, args, effective_cwd) for a `git ...` invocation."""
    idx = next((i for i, t in enumerate(tokens) if os.path.basename(t) == "git"), None)
    if idx is None:
        return None
    rest = tokens[idx + 1 :]
    while rest and rest[0].startswith("-"):
        opt = rest.pop(0)
        if opt.startswith("-C") and len(opt) > 2:
            cwd = os.path.join(cwd, opt[2:])
        elif opt in ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env") and rest:
            val = rest.pop(0)
            if opt == "-C":
                cwd = os.path.join(cwd, val)
    return (rest[0], rest[1:], cwd) if rest else None


def gh_subcommand(tokens: list[str]) -> list[str]:
    """Return `gh` subcommand + args after stripping binary path and global flags."""
    idx = next((i for i, t in enumerate(tokens) if os.path.basename(t) == "gh"), None)
    if idx is None:
        return []
    rest = tokens[idx + 1 :]
    while rest and rest[0].startswith("-"):
        opt = rest.pop(0)
        if opt in ("-R", "--repo") and rest:
            rest.pop(0)
    return rest


def gh_repo_flags(tokens: list[str]) -> list[str]:
    """Extract `-R <repo>` or `--repo=<repo>` from a `gh` command."""
    idx = next((i for i, t in enumerate(tokens) if os.path.basename(t) == "gh"), None)
    if idx is None:
        return []
    rest = tokens[idx + 1 :]
    for i, opt in enumerate(rest):
        if opt in ("-R", "--repo") and i + 1 < len(rest):
            return ["-R", rest[i + 1]]
        if opt.startswith("--repo="):
            return [opt]
    return []


def push_block_reason(args: list[str], cwd: str) -> str | None:
    flags, positional, has_repo = [], [], False
    i = 0
    while i < len(args):
        arg = args[i]
        if arg.startswith("-"):
            flags.append(arg)
            if arg == "--repo" or arg.startswith("--repo="):
                has_repo = True
            if arg in ("--repo", "-o", "--push-option", "--receive-pack", "--exec") and i + 1 < len(args):
                i += 1
        else:
            positional.append(arg)
        i += 1
    if "--all" in flags or "--mirror" in flags:
        return "Blocked `git push --all/--mirror` (may update main/master)."
    refspecs = positional if has_repo else positional[1:]
    implicit = not refspecs or any(r.lstrip("+") == "HEAD" for r in refspecs)
    for ref in refspecs:
        dest = ref.lstrip("+").split(":")[-1].removeprefix("refs/heads/")
        if dest in PROTECTED_BRANCHES:
            return f"Blocked push to `{dest}`. Push a feature branch and open a PR."
    if implicit:
        branch = git(cwd, "rev-parse", "--abbrev-ref", "HEAD")
        upstream = git(cwd, "rev-parse", "--abbrev-ref", "@{u}").split("/")[-1]
        if branch in PROTECTED_BRANCHES or (not refspecs and upstream in PROTECTED_BRANCHES):
            return f"Blocked push from `{branch}` that would update main/master. Use a feature branch."
    return None


def destructive_git_reason(subcmd: str, args: list[str]) -> str | None:
    if "--no-verify" in args or (subcmd == "commit" and "-n" in args):
        return "Blocked `--no-verify` (do not bypass git hooks)."
    if subcmd == "reset" and "--hard" in args:
        return "Blocked `git reset --hard` (irreversible loss of uncommitted changes)."
    if subcmd == "clean" and any(a == "--force" or (a.startswith("-") and "f" in a and not a.startswith("--")) for a in args):
        return "Blocked `git clean -f` (irreversible deletion of untracked files)."
    if subcmd == "stash" and args[:1] in (["drop"], ["clear"]):
        return f"Blocked `git stash {args[0]}` (irreversible loss of stashed work)."
    if subcmd == "checkout" and ("--" in args or "." in args):
        return "Blocked `git checkout` discarding working-tree changes."
    if subcmd == "restore":
        has_staged = any(a == "--staged" or (a.startswith("-") and not a.startswith("--") and "S" in a) for a in args)
        has_worktree = any(a == "--worktree" or (a.startswith("-") and not a.startswith("--") and "W" in a) for a in args)
        if has_worktree or not has_staged:
            return "Blocked `git restore` discarding working-tree changes (use `--staged` without `--worktree` to only unstage)."
    return None


def is_secret_path(path: str) -> bool:
    expanded = os.path.expanduser(path).replace("\\", "/")
    return bool(SECRET_FILE_RE.search(expanded))


def is_guardrail_path(path: str) -> bool:
    norm = path.replace("\\", "/")
    return any(re.search(p, norm) for p in GUARDRAIL_PATH_PATTERNS)


def is_ui_path(path: str) -> bool:
    norm = path.replace("\\", "/")
    return bool(UI_PATH_RE.search(norm)) and not bool(UI_IGNORE_RE.search(norm))


def branch_diff(root: str) -> tuple[int, int, list[str], list[str]] | None:
    base = next(
        (b for b in ("origin/main", "origin/master", "main", "master")
         if git(root, "rev-parse", "--verify", "--quiet", b)),
        None,
    )
    if not base:
        return None
    proc = subprocess.run(
        ["git", "diff", "--numstat", f"{base}...HEAD"],
        cwd=root, capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        return None
    files, lines = [], 0
    for row in proc.stdout.strip().splitlines():
        added, deleted, path = (row.split("\t") + ["", "", ""])[:3]
        files.append(path)
        lines += sum(int(n) for n in (added, deleted) if n.isdigit())
    sensitive = [f for f in files if any(re.search(p, f) for p in SENSITIVE_PATH_PATTERNS)]
    ui_files = [f for f in files if is_ui_path(f)]
    return len(files), lines, sensitive, ui_files


def match_head_commit(args: list[str]) -> str | None:
    for i, arg in enumerate(args):
        if arg == "--match-head-commit" and i + 1 < len(args):
            return args[i + 1]
        if arg.startswith("--match-head-commit="):
            return arg.split("=", 1)[1]
    return None


def pr_ref_from_merge_args(args: list[str]) -> str | None:
    value_flags = {"--match-head-commit", "--author-email", "--body", "-b", "--body-file", "-F", "--subject", "-t", "--repo", "-R"}
    i = 0
    while i < len(args):
        arg = args[i]
        if arg in value_flags:
            i += 2
            continue
        if arg.startswith("-"):
            i += 1
            continue
        return arg
    return None


def release_category_labels(release_yml: Path) -> set[str] | None:
    """Extract non-wildcard label names from `.github/release.yml`, or `None` if wildcard-only."""
    try:
        text = release_yml.read_text(encoding="utf-8")
    except OSError:
        return set(DEFAULT_RELEASE_LABELS)
    labels: set[str] = set()
    saw_wildcard = False
    in_labels = False
    label_indent = 0
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip())
        stripped = line.strip()
        if stripped.startswith("labels:"):
            rest = stripped.split(":", 1)[1].strip()
            if rest.startswith("[") and rest.endswith("]"):
                for item in rest[1:-1].split(","):
                    val = item.strip().strip("\"'")
                    if val == "*":
                        saw_wildcard = True
                    elif val:
                        labels.add(val)
                in_labels = False
            else:
                in_labels = True
                label_indent = indent
            continue
        if in_labels:
            if stripped.startswith("-") and indent >= label_indent:
                val = stripped[1:].strip().strip("\"'")
                if val == "*":
                    saw_wildcard = True
                elif val:
                    labels.add(val)
            elif indent <= label_indent:
                in_labels = False
    if not labels and saw_wildcard:
        return None
    return labels or set(DEFAULT_RELEASE_LABELS)


def pr_metadata_problems(
    pr_ref: str | None,
    repo_flags: list[str],
    cwd: str,
    ui_files: list[str],
    valid_labels: set[str] | None,
) -> list[str]:
    cmd = ["gh", *repo_flags, "pr", "view"]
    if pr_ref:
        cmd.append(pr_ref)
    cmd.extend(["--json", "body,labels"])
    try:
        proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=4, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return [f"cannot verify PR metadata ({exc})"]
    if proc.returncode != 0:
        return ["cannot verify PR metadata via `gh pr view`"]
    try:
        data = json.loads(proc.stdout or "")
    except json.JSONDecodeError:
        return ["cannot parse PR metadata JSON from `gh pr view`"]
    if not isinstance(data, dict):
        return ["cannot parse PR metadata JSON from `gh pr view`"]

    problems: list[str] = []
    if ui_files:
        body = str(data.get("body") or "")
        has_img = bool(re.search(r"!\[[^\]]*\]\(https://[^)]*(?:pr-assets|/blob/[0-9a-f]{7,40}/pr-\d+/)[^)]*\)", body))
        has_waiver = bool(re.search(r"(?:^|\s)(?:screenshots-waived:|no-ui-change\b)", body, re.IGNORECASE))
        if not (has_img or has_waiver):
            problems.append(
                f"UI files changed ({', '.join(ui_files[:3])}): PR body is missing `pr-assets` screenshot links (run `pr-evidence`)"
            )
    if valid_labels is not None:
        names = {
            str(lbl.get("name"))
            for lbl in (data.get("labels") or [])
            if isinstance(lbl, dict) and lbl.get("name")
        }
        if not (names & valid_labels):
            choices = ", ".join(sorted(valid_labels))
            problems.append(f"PR is missing a `.github/release.yml` category label ({choices})")
    return problems


def pr_create_decision(args: list[str], cwd: str) -> tuple[str, str]:
    if "-h" in args or "--help" in args:
        return "allow", "gh pr create help"
    body_text: str | None = None
    body_file: str | None = None
    i = 0
    while i < len(args):
        arg = args[i]
        if arg in ("--body", "-b") and i + 1 < len(args):
            body_text = args[i + 1]
            i += 2
            continue
        if arg.startswith(("--body=", "-b=")):
            body_text = arg.split("=", 1)[1]
        elif arg.startswith("-b") and len(arg) > 2:
            body_text = arg[2:]
        elif arg in ("--body-file", "-F") and i + 1 < len(args):
            body_file = args[i + 1]
            i += 2
            continue
        elif arg.startswith(("--body-file=", "-F=")):
            body_file = arg.split("=", 1)[1]
        elif arg.startswith("-F") and len(arg) > 2:
            body_file = arg[2:]
        i += 1

    if body_file is not None:
        if body_file == "-":
            return (
                "force_ask",
                (
                    "Cannot inspect `--body-file -` (stdin) for a closing issue reference (`Closes #<n>`). "
                    "Write the PR body to a regular file or pass `--body`."
                ),
            )
        expanded = os.path.expanduser(body_file)
        path = Path(expanded) if os.path.isabs(expanded) else Path(cwd) / expanded
        if is_secret_path(body_file) or is_secret_path(str(path)) or (
            path.exists() and is_secret_path(str(path.resolve()))
        ):
            return "deny", f"Blocked reading secret file `{body_file}` via `--body-file`."
        try:
            st = path.stat()
            if stat.S_ISREG(st.st_mode):
                with path.open("r", encoding="utf-8", errors="replace") as fh:
                    content = fh.read(MAX_BODY_FILE_BYTES)
                if ISSUE_CLOSE_RE.search(content):
                    return "allow", "Closing GitHub issue reference verified in `--body-file`."
        except OSError:
            pass
    elif body_text is not None and ISSUE_CLOSE_RE.search(body_text):
        return "allow", "Closing GitHub issue reference verified in `--body`."

    return (
        "force_ask",
        (
            "PR creation requires a closing GitHub issue reference (`Closes #<n>` or `Closes <owner>/<repo>#<n>`) "
            "in `--body` or `--body-file`. Create/link a board-ready issue via `github-projects` Playbook 5 "
            "(do not rely on `--fill` alone), or request human approval."
        ),
    )


def is_raw_pr_create(cmd_name: str, cmd_args: list[str], gh_args: list[str]) -> bool:
    if cmd_name == "gh":
        if "createPullRequest" in " ".join(gh_args):
            return True
        api_args = gh_args[1:]
        has_path = False
        method: str | None = None
        has_body_flag = False
        i = 0
        while i < len(api_args):
            arg = api_args[i]
            if arg in ("-X", "--method") and i + 1 < len(api_args):
                method = api_args[i + 1]
                i += 2
                continue
            if arg.startswith("--method="):
                method = arg.split("=", 1)[1]
            elif arg.startswith("-X") and len(arg) > 2:
                method = arg[2:]
            elif arg in ("-f", "-F", "--field", "--raw-field", "--input") and i + 1 < len(api_args):
                has_body_flag = True
                i += 2
                continue
            elif arg.startswith(("--field=", "--raw-field=", "--input=", "-f=", "-F=")) or (
                arg.startswith(("-f", "-F")) and len(arg) > 2
            ):
                has_body_flag = True
            elif not arg.startswith("-") and RAW_PR_CREATE_PATH_RE.search(arg):
                has_path = True
            i += 1
        is_post = method.upper() == "POST" if method is not None else has_body_flag
        return has_path and is_post

    if cmd_name == "curl":
        has_path = False
        method = None
        has_get = False
        has_data_flag = False
        i = 0
        while i < len(cmd_args):
            arg = cmd_args[i]
            if arg in ("-X", "--request") and i + 1 < len(cmd_args):
                method = cmd_args[i + 1]
                i += 2
                continue
            if arg.startswith("--request="):
                method = arg.split("=", 1)[1]
            elif arg.startswith("-X") and len(arg) > 2:
                method = arg[2:]
            elif arg == "--url" and i + 1 < len(cmd_args):
                url = cmd_args[i + 1]
                if re.match(r"^https?://", url) and RAW_PR_CREATE_PATH_RE.search(url):
                    has_path = True
                i += 2
                continue
            elif arg.startswith("--url="):
                url = arg.split("=", 1)[1]
                if re.match(r"^https?://", url) and RAW_PR_CREATE_PATH_RE.search(url):
                    has_path = True
            elif arg in ("-G", "--get"):
                has_get = True
            elif arg in ("-d", "--data", "--data-raw", "--data-binary", "--data-urlencode", "--json") and i + 1 < len(cmd_args):
                has_data_flag = True
                i += 2
                continue
            elif arg.startswith(("--data=", "--data-raw=", "--data-binary=", "--data-urlencode=", "--json=", "-d=")) or (
                arg.startswith("-d") and len(arg) > 2
            ):
                has_data_flag = True
            elif not arg.startswith("-") and re.match(r"^https?://", arg) and RAW_PR_CREATE_PATH_RE.search(arg):
                has_path = True
            i += 1
        is_post = method.upper() == "POST" if method is not None else (not has_get and has_data_flag)
        return has_path and is_post

    return False


def merge_decision(args: list[str], cwd: str, repo_flags: list[str] | None = None) -> tuple[str, str]:
    root = git(cwd, "rev-parse", "--show-toplevel")
    if not root:
        return "force_ask", "Not in a git repo; cannot verify Lane A receipt."
    try:
        receipt = json.loads((Path(root) / RECEIPT).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return "force_ask", f"No valid {RECEIPT}; this is not an authorized Lane A merge."

    head = git(root, "rev-parse", "HEAD")
    pinned = match_head_commit(args)
    problems = []
    if receipt.get("lane") != "A":
        problems.append("receipt lane is not 'A'")
    if receipt.get("headSha") != head:
        problems.append("receipt headSha does not match local HEAD (stale)")
    if pinned != receipt.get("headSha"):
        problems.append("`--match-head-commit <receipt headSha>` is required so GitHub merges exactly the verified commit")
    diff = branch_diff(root)
    if diff is None:
        problems.append("cannot compute branch diff against main/master")
    else:
        files, lines, sensitive, ui_files = diff
        if files > MAX_LANE_A_FILES:
            problems.append(f"{files} files changed (limit {MAX_LANE_A_FILES})")
        if lines > MAX_LANE_A_LINES:
            problems.append(f"{lines} lines changed (limit {MAX_LANE_A_LINES})")
        if sensitive:
            problems.append(f"sensitive paths touched: {', '.join(sensitive[:5])}")
        if not problems:
            release_yml = Path(root) / ".github" / "release.yml"
            valid_labels = release_category_labels(release_yml) if release_yml.is_file() else None
            if ui_files or valid_labels is not None:
                problems.extend(
                    pr_metadata_problems(
                        pr_ref_from_merge_args(args),
                        repo_flags or [],
                        root,
                        ui_files,
                        valid_labels,
                    )
                )
    if problems:
        return "force_ask", "Lane A gate needs human approval: " + "; ".join(problems)
    return "allow", "Lane A receipt, head pin, and diff bounds verified."


def unwrapped_cmd(tokens: list[str]) -> tuple[str, list[str]]:
    i = 0
    while i < len(tokens):
        if re.match(r"^[A-Za-z_]\w*=.*$", tokens[i]):
            i += 1
            continue
        name = os.path.basename(tokens[i])
        if name in SHELL_WRAPPERS:
            i += 1
            while i < len(tokens) and tokens[i].startswith("-"):
                i += 2 if tokens[i] in WRAPPER_VALUE_FLAGS else 1
            continue
        return name, tokens[i + 1 :]
    return "", []


def check_run_command(args: dict, cwd: str) -> None:
    cmd = str(args.get("CommandLine") or "")
    effective_cwd = str(args.get("Cwd") or cwd)
    ask_reason: str | None = None

    for tokens in segments(cmd):
        prev_redir = False
        for tok in tokens:
            m = re.match(r"^(?:\d+|&)?<+(.+)$", tok)
            target = m.group(1) if m else (tok if prev_redir else "")
            if target and is_secret_path(target):
                emit("deny", f"Blocked reading secret file `{target}`.")
            prev_redir = bool(re.match(r"^(?:\d+|&)?<$", tok))
        cmd_name, cmd_args = unwrapped_cmd(tokens)
        if cmd_name in SHELL_READ_CMDS:
            for tok in cmd_args:
                if not tok.startswith("-") and is_secret_path(tok):
                    emit("deny", f"Blocked reading secret file `{tok}`.")
                if "=" in tok and not tok.startswith("/"):
                    val = tok.split("=", 1)[1]
                    if is_secret_path(val):
                        emit("deny", f"Blocked reading secret file `{val}`.")
        sub = git_subcommand(tokens, effective_cwd)
        if sub:
            reason = destructive_git_reason(sub[0], sub[1])
            if reason:
                emit("deny", reason)
            if sub[0] == "push":
                reason = push_block_reason(sub[1], sub[2])
                if reason:
                    emit("deny", reason)
                if ("--force" in sub[1] or "-f" in sub[1]) and "--force-with-lease" not in sub[1]:
                    ask_reason = ask_reason or "Force-pushing without `--force-with-lease` requires human approval."

    for tokens in shell_commands(cmd):
        cmd_name, cmd_args = unwrapped_cmd(tokens)
        if cmd_name == "gh":
            gh_tokens = ["gh", *cmd_args]
            gh_args = gh_subcommand(gh_tokens)
            if gh_args[:2] == ["pr", "create"]:
                decision, reason = pr_create_decision(gh_args[2:], effective_cwd)
                if decision == "deny":
                    emit("deny", reason)
                if decision == "force_ask":
                    ask_reason = ask_reason or reason
            elif gh_args[:2] == ["pr", "merge"]:
                decision, reason = merge_decision(gh_args[2:], effective_cwd, gh_repo_flags(gh_tokens))
                if decision == "force_ask":
                    ask_reason = ask_reason or reason
            elif gh_args[:1] == ["api"]:
                if re.search(
                    r"pulls/\d+/merge|mergePullRequest|enablePullRequestAutoMerge", " ".join(gh_args)
                ):
                    ask_reason = ask_reason or "Merging via `gh api` bypasses the Lane A gate; use `gh pr merge`."
                if is_raw_pr_create("gh", cmd_args, gh_args):
                    ask_reason = ask_reason or "Creating a PR via `gh api` bypasses the closing-issue gate; use `gh pr create`."
        elif cmd_name == "curl" and is_raw_pr_create("curl", cmd_args, []):
            ask_reason = ask_reason or "Creating a PR via `curl` bypasses the closing-issue gate; use `gh pr create`."

    if ask_reason:
        emit("force_ask", ask_reason)
    emit("allow")


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except json.JSONDecodeError as exc:
        emit("deny", f"Invalid hook JSON payload: {exc}")
    call = data.get("toolCall") or {}
    name = call.get("name")
    args = call.get("args") or {}
    cwd = str(data.get("cwd") or os.getcwd())

    if name == "run_command":
        check_run_command(args, cwd)
    if name == "view_file":
        path = str(args.get("AbsolutePath") or "")
        if path and is_secret_path(path):
            emit("deny", f"Blocked reading secret file `{path}`.")
    if name in ("replace_file_content", "write_to_file"):
        path = str(args.get("TargetFile") or "")
        if path and is_secret_path(path):
            emit("deny", f"Blocked writing secret file `{path}`.")
        if path and is_guardrail_path(path):
            emit("force_ask", f"Editing guardrail/CI file `{path}` requires human approval.")
    emit("allow")


if __name__ == "__main__":
    main()
