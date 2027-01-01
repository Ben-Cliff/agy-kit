#!/usr/bin/env python3
"""Antigravity PreToolUse hook: early-warning push guard and Lane A merge gate.

Best-effort only: it parses shell text, so it cannot catch every way to push or
merge. GitHub branch protection on main/master is the real control.

This file is the single source of truth for Lane A limits and sensitive paths.
"""

from __future__ import annotations

import json
import os
import posixpath
import re
import shlex
import stat
import subprocess
import sys
from pathlib import Path

MAX_LANE_A_FILES = 5
MAX_LANE_A_LINES = 250
MAX_BODY_FILE_BYTES = 256 * 1024
PROTECTED_BRANCHES = {"main", "master"}
RELEASE_CATEGORY_LABELS = {"enhancement", "bug", "documentation", "dependencies", "ignore-for-release"}
ISSUE_CLOSE_RE = re.compile(
    r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s+(?:[\w.-]+/[\w.-]+)?#\d+",
    re.IGNORECASE,
)
RAW_PR_CREATE_ENDPOINT_RE = re.compile(
    r"(?:^|/)repos/[^/\s'\"]+/[^/\s'\"]+/pulls/?(?:[?#]|$)",
    re.IGNORECASE,
)
RAW_PR_CREATE_CURL_URL_RE = re.compile(
    r"^(?:https?://)?[^/\s'\"]+/repos/[^/\s'\"]+/[^/\s'\"]+/pulls/?(?:[?#]|$)",
    re.IGNORECASE,
)
GH_API_MERGE_RE = re.compile(r"pulls/\d+/merge|mergePullRequest|enablePullRequestAutoMerge")
PR_CREATE_VALUE_FLAGS = {
    "--title", "-t", "--base", "-B", "--head", "-H", "--assignee", "-a",
    "--label", "-l", "--milestone", "-m", "--project", "-p", "--reviewer", "-r",
    "--template", "-T", "--recover", "--attach", "--body", "-b", "--body-file", "-F",
    "--repo", "-R",
}
PR_MERGE_VALUE_FLAGS = {
    "--match-head-commit", "--author-email", "--body", "-b", "--body-file", "-F",
    "--subject", "-t", "--repo", "-R",
}
GH_API_VALUE_FLAGS = {
    "-H", "--header", "-q", "--jq", "-t", "--template", "--cache",
    "--hostname", "-p", "--preview", "-f", "--raw-field", "-F", "--field",
    "--input", "-X", "--method",
}
CURL_VALUE_FLAGS = {
    "-H", "--header", "-u", "--user", "-A", "--user-agent", "-e", "--referer",
    "-b", "--cookie", "-c", "--cookie-jar", "-o", "--output", "-D", "--dump-header",
    "-w", "--write-out", "-m", "--max-time", "--connect-timeout", "--resolve",
    "--cacert", "--cert", "--key", "-x", "--proxy", "-T", "--upload-file",
    "-K", "--config", "-d", "--data", "--data-raw", "--data-binary",
    "--data-urlencode", "--data-ascii", "--json", "-F", "--form", "-X", "--request",
    "--url",
}
CURL_DATA_FLAGS = {
    "-d", "--data", "--data-raw", "--data-binary", "--data-urlencode",
    "--data-ascii", "--json", "-F", "--form",
}
SHELL_INTERPRETERS = {"sh", "bash", "zsh", "dash"}
SHELL_OPTION_VALUE_FLAGS = {"--rcfile", "--init-file"}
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
SHELL_WRAPPERS = {
    "env", "command", "builtin", "sudo", "nice", "nohup", "time", "xargs",
    "sh", "bash", "zsh", "dash", "eval",
}
WRAPPER_VALUE_FLAGS: dict[str, set[str]] = {
    "env": {"-u", "--unset", "-C", "--chdir"},
    "sudo": {"-u", "--user", "-g", "--group", "-p", "--prompt", "-C", "--close-from", "-D", "--chdir", "-h", "--host"},
    "nice": {"-n", "--adjustment"},
    "xargs": {"-I", "-L", "-P", "-n", "-s", "-a", "--arg-file", "-d", "--delimiter", "-E"},
    "sh": {"-o", "-O", "--rcfile", "--init-file"},
    "bash": {"-o", "-O", "--rcfile", "--init-file"},
    "zsh": {"-o"},
    "dash": {"-o"},
}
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


def gh_split_subcmd(
    tokens: list[str], value_flags: set[str], count: int
) -> tuple[tuple[str, ...], list[str]]:
    """Locate the first `count` positional words under `value_flags`, keeping all flags."""
    short_vals = {f[1:] for f in value_flags if len(f) == 2 and f.startswith("-")}
    pos_indices: list[int] = []
    i = 0
    while i < len(tokens) and len(pos_indices) < count:
        tok = tokens[i]
        if tok == "--":
            break
        if tok.startswith("--"):
            i += 2 if ("=" not in tok and tok in value_flags and i + 1 < len(tokens)) else 1
            continue
        if tok.startswith("-") and len(tok) > 1:
            consumed_next = False
            for idx, ch in enumerate(tok[1:], start=1):
                if ch in short_vals:
                    if idx == len(tok) - 1 and i + 1 < len(tokens):
                        consumed_next = True
                    break
            i += 2 if consumed_next else 1
            continue
        pos_indices.append(i)
        i += 1
    subcmd = tuple(tokens[j] for j in pos_indices)
    skip = set(pos_indices)
    return subcmd, [t for idx, t in enumerate(tokens) if idx not in skip]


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


def iter_pflags(args: list[str], value_flags: set[str]) -> list[tuple[str | None, str]]:
    """Parse pflag/cobra args into (flag_or_None, value) pairs."""
    short_vals = {f[1:] for f in value_flags if len(f) == 2 and f.startswith("-")}
    out: list[tuple[str | None, str]] = []
    end_flags = False
    i = 0
    while i < len(args):
        arg = args[i]
        if not end_flags and arg == "--":
            end_flags = True
            i += 1
            continue
        if not end_flags and arg.startswith("--"):
            if "=" in arg:
                k, v = arg.split("=", 1)
                out.append((k, v))
                i += 1
            elif arg in value_flags and i + 1 < len(args):
                out.append((arg, args[i + 1]))
                i += 2
            else:
                out.append((arg, ""))
                i += 1
            continue
        if not end_flags and arg.startswith("-") and len(arg) > 1:
            consumed_next = False
            for idx, ch in enumerate(arg[1:], start=1):
                if ch in short_vals:
                    rest = arg[idx + 1 :]
                    if rest.startswith("="):
                        val = rest[1:]
                    elif rest:
                        val = rest
                    elif i + 1 < len(args):
                        val, consumed_next = args[i + 1], True
                    else:
                        val = ""
                    out.append((f"-{ch}", val))
                    break
                out.append((f"-{ch}", ""))
            i += 2 if consumed_next else 1
            continue
        out.append((None, arg))
        i += 1
    return out


def match_head_commit(args: list[str]) -> str | None:
    return next(
        (val or None for flag, val in iter_pflags(args, PR_MERGE_VALUE_FLAGS) if flag == "--match-head-commit"),
        None,
    )


def pr_ref_from_merge_args(args: list[str]) -> str | None:
    return next((val for flag, val in iter_pflags(args, PR_MERGE_VALUE_FLAGS) if flag is None), None)


def has_ui_evidence(body: str) -> bool:
    has_img = bool(re.search(r"!\[[^\]]*\]\(https://[^)]*(?:pr-assets|/blob/[0-9a-f]{7,40}/pr-\d+/)[^)]*\)", body))
    has_waiver = bool(re.search(r"(?:^|\s)(?:screenshots-waived:|no-ui-change\b)", body, re.IGNORECASE))
    return has_img or has_waiver


def release_yml_needs_labels(path: Path) -> bool:
    """True if release.yml exists and has any category label besides the `*` catch-all."""
    try:
        cats = path.read_text(encoding="utf-8").partition("categories:")[2]
    except OSError:
        return path.exists()
    except ValueError:
        return True
    items = [m for m in re.findall(r"^\s*-\s+(.+?)\s*$", cats, re.MULTILINE) if not re.match(r"^[\w-]+:", m)]
    for inline in re.findall(r"labels:\s*\[([^\]]*)\]", cats):
        items.extend(inline.split(","))
    labels = [v.strip().strip("'\"") for v in items if v.strip()]
    return not labels or any(v != "*" for v in labels)


def pr_metadata_problems(
    pr_ref: str | None,
    repo_flags: list[str],
    cwd: str,
    ui_files: list[str],
    check_labels: bool,
) -> list[str]:
    cmd = ["gh", *repo_flags, "pr", "view"]
    if pr_ref:
        cmd.append(pr_ref)
    if check_labels:
        cmd.extend(["--json", "body,labels"])
    else:
        cmd.extend(["--json", "body", "--jq", ".body"])
    try:
        proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=4, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        if check_labels:
            return [f"cannot verify PR metadata ({exc})"]
        return [f"UI files changed ({', '.join(ui_files[:3])}): cannot verify PR screenshot evidence ({exc})"]
    if proc.returncode != 0:
        if check_labels:
            return ["cannot verify PR metadata via `gh pr view`"]
        return [f"UI files changed ({', '.join(ui_files[:3])}): cannot verify PR screenshot evidence via `gh pr view`"]

    problems: list[str] = []
    if check_labels:
        try:
            data = json.loads(proc.stdout or "")
        except json.JSONDecodeError:
            return ["cannot verify PR metadata via `gh pr view` (invalid JSON)"]
        if not isinstance(data, dict):
            return ["cannot verify PR metadata via `gh pr view` (unexpected JSON)"]
        body = data.get("body") if isinstance(data.get("body"), str) else ""
        raw_labels = data.get("labels")
        if not isinstance(raw_labels, list):
            problems.append("cannot verify PR labels via `gh pr view`")
        else:
            names = {
                str(item.get("name", "") if isinstance(item, dict) else item).strip().lower()
                for item in raw_labels
            }
            if not (names & RELEASE_CATEGORY_LABELS):
                problems.append(
                    "PR is missing a release category label "
                    "(enhancement, bug, documentation, dependencies, or ignore-for-release)"
                )
    else:
        body = proc.stdout or ""

    if ui_files and not has_ui_evidence(body):
        problems.append(
            f"UI files changed ({', '.join(ui_files[:3])}): "
            "PR body is missing `pr-assets` screenshot links (run `pr-evidence`)"
        )
    return problems


def merge_decision(args: list[str], cwd: str) -> tuple[str, str]:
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
        need_labels = release_yml_needs_labels(Path(root) / ".github" / "release.yml")
        if (ui_files or need_labels) and not problems:
            repo: str | None = None
            for flag, val in iter_pflags(args, PR_MERGE_VALUE_FLAGS):
                if flag in ("-R", "--repo") and val:
                    repo = val
            problems.extend(
                pr_metadata_problems(
                    pr_ref_from_merge_args(args),
                    ["-R", repo] if repo else [],
                    root,
                    ui_files=ui_files,
                    check_labels=need_labels,
                )
            )
    if problems:
        return "force_ask", "Lane A gate needs human approval: " + "; ".join(problems)
    return "allow", "Lane A receipt, head pin, and diff bounds verified."


def skip_wrapper_flags(name: str, tokens: list[str], i: int) -> int:
    val_flags = WRAPPER_VALUE_FLAGS.get(name, set())
    short_vals = {f[1:] for f in val_flags if len(f) == 2 and f.startswith("-")}
    while i < len(tokens) and tokens[i].startswith("-"):
        tok = tokens[i]
        if tok == "--":
            return i + 1
        if tok.startswith("--"):
            i += 2 if ("=" not in tok and tok in val_flags and i + 1 < len(tokens)) else 1
            continue
        if len(tok) > 1:
            consumed_next = False
            for idx, ch in enumerate(tok[1:], start=1):
                if ch in short_vals:
                    if idx == len(tok) - 1 and i + 1 < len(tokens):
                        consumed_next = True
                    break
            i += 2 if consumed_next else 1
            continue
        break
    return i


def unwrapped_cmd(tokens: list[str]) -> tuple[str, list[str]]:
    i = 0
    while i < len(tokens):
        if re.match(r"^[A-Za-z_]\w*=.*$", tokens[i]):
            i += 1
            continue
        name = os.path.basename(tokens[i])
        if name in SHELL_WRAPPERS:
            i = skip_wrapper_flags(name, tokens, i + 1)
            continue
        return name, tokens[i + 1 :]
    return "", []


def shell_script_arg(tokens: list[str]) -> str | None:
    i = 0
    while i < len(tokens):
        if re.match(r"^[A-Za-z_]\w*=.*$", tokens[i]):
            i += 1
            continue
        name = os.path.basename(tokens[i])
        if name == "eval":
            rest = tokens[i + 1 :]
            if rest[:1] == ["--"]:
                rest = rest[1:]
            return " ".join(rest).strip() or None
        if name in SHELL_INTERPRETERS:
            j, has_c = i + 1, False
            while j < len(tokens) and tokens[j][:1] in ("-", "+"):
                opt = tokens[j]
                if opt == "--":
                    j += 1
                    break
                if opt in SHELL_OPTION_VALUE_FLAGS:
                    j += 2
                    continue
                if opt == "--command":
                    has_c = True
                elif not opt.startswith("--"):
                    has_c = has_c or "c" in opt[1:]
                    j += 1 + sum(ch in "oO" for ch in opt[1:])
                    continue
                j += 1
            return tokens[j] if has_c and j < len(tokens) else None
        if name in SHELL_WRAPPERS:
            i = skip_wrapper_flags(name, tokens, i + 1)
            continue
        return None
    return None


def strip_shell_comments(cmd: str) -> str:
    """Collapse non-single-quoted `\\<newline>` continuations and strip unquoted `#` comments."""
    out: list[str] = []
    i, n, word_boundary = 0, len(cmd), True
    while i < n:
        ch = cmd[i]
        if ch == "\\":
            if cmd[i + 1 : i + 2] == "\n":
                i += 2
                continue
            out.append(cmd[i : i + 2])
            word_boundary = False
            i += 2
            continue
        if ch == "'":
            end = cmd.find("'", i + 1)
            j = n if end < 0 else end + 1
            out.append(cmd[i:j])
            word_boundary = False
            i = j
            continue
        if ch in ('"', "`"):
            quote = ch
            out.append(quote)
            j = i + 1
            while j < n and cmd[j] != quote:
                if cmd[j] == "\\":
                    if cmd[j + 1 : j + 2] != "\n":
                        out.append(cmd[j : j + 2])
                    j += 2
                else:
                    out.append(cmd[j])
                    j += 1
            if j < n:
                out.append(quote)
                j += 1
            word_boundary = False
            i = j
            continue
        if ch == "#" and word_boundary:
            end = cmd.find("\n", i + 1)
            i = n if end < 0 else end
            continue
        out.append(ch)
        word_boundary = ch in " \t\r\n;&|()<>"
        i += 1
    return "".join(out)


def unescape_double_quotes_for_shlex(cmd: str) -> str:
    """Normalize POSIX `\\`` and `\\$` inside double quotes for `shlex`."""
    out: list[str] = []
    i, n, in_double = 0, len(cmd), False
    while i < n:
        ch = cmd[i]
        if ch == "'" and not in_double:
            end = cmd.find("'", i + 1)
            j = n if end < 0 else end + 1
            out.append(cmd[i:j])
            i = j
            continue
        if ch == "\\":
            nxt = cmd[i + 1 : i + 2]
            if in_double and nxt in ("`", "$"):
                out.append(nxt)
            else:
                out.append(cmd[i : i + 2])
            i += 2
            continue
        if ch == '"':
            in_double = not in_double
        out.append(ch)
        i += 1
    return "".join(out)


def substitutions(cmd: str) -> list[str]:
    """Return bodies of `...` and $(...) the shell would run (skips single quotes and escapes)."""
    out: list[str] = []
    i, n, in_double = 0, len(cmd), False
    while i < n:
        ch = cmd[i]
        if ch == "\\":
            i += 2
            continue
        if ch == "'" and not in_double:
            end = cmd.find("'", i + 1)
            i = n if end < 0 else end + 1
            continue
        if ch == '"':
            in_double = not in_double
        elif ch == "`":
            j = i + 1
            while j < n and cmd[j] != "`":
                j += 2 if cmd[j] == "\\" else 1
            out.append(cmd[i + 1 : j])
            i = j + 1
            continue
        elif cmd.startswith("$(", i):
            depth, j, wb = 1, i + 2, True
            while j < n and depth:
                c = cmd[j]
                if c == "\\":
                    if cmd[j + 1 : j + 2] != "\n":
                        wb = False
                    j += 2
                    continue
                if c == "'":
                    end = cmd.find("'", j + 1)
                    j = n if end < 0 else end + 1
                    wb = False
                    continue
                if c in ('"', "`"):
                    q = c
                    j += 1
                    while j < n and cmd[j] != q:
                        j += 2 if cmd[j] == "\\" else 1
                    j = min(n, j + 1)
                    wb = False
                    continue
                if c == "#" and wb:
                    end = cmd.find("\n", j + 1)
                    j = n if end < 0 else end
                    continue
                if c == "(":
                    depth += 1
                elif c == ")":
                    depth -= 1
                wb = c in " \t\r\n;&|()<>"
                j += 1
            out.append(cmd[i + 2 : j - 1 if depth == 0 else j])
            i = j
            continue
        i += 1
    return out


def command_segments(cmd: str, _depth: int = 0) -> list[list[str]]:
    """Split a shell command preserving quotes and unwrapping `sh -c`/`eval` scripts and substitutions."""
    if _depth > 4:
        return []
    clean = strip_shell_comments(cmd)
    subs = substitutions(clean)
    try:
        lex = shlex.shlex(unescape_double_quotes_for_shlex(clean), posix=True, punctuation_chars=";&|()\n")
        lex.whitespace = " \t\r"
        lex.whitespace_split = True
        lex.commenters = ""
        tokens = list(lex)
    except ValueError:
        return segments(clean)
    out: list[list[str]] = []
    cur: list[str] = []
    for tok in tokens:
        if tok and set(tok) <= set(";&|()\n"):
            if cur:
                out.append(cur)
                cur = []
        else:
            cur.append(tok)
    if cur:
        out.append(cur)
    expanded: list[list[str]] = []
    for seg in out:
        script = shell_script_arg(seg)
        if script and _depth < 4:
            expanded.extend(command_segments(script, _depth + 1))
        else:
            expanded.append(seg)
    for sub in subs:
        expanded.extend(command_segments(sub, _depth + 1))
    return expanded


def candidate_paths(raw_path: str, cwd: str) -> list[Path]:
    expanded = Path(raw_path).expanduser()
    primary = expanded if expanded.is_absolute() else Path(cwd) / expanded
    if raw_path.startswith("~"):
        literal = Path(cwd) / raw_path
        return [primary, literal] if literal != primary else [primary]
    return [primary]


def secret_path_reason(raw_path: str, cwd: str) -> str | None:
    if not raw_path or raw_path == "-":
        return None
    if is_secret_path(raw_path):
        return f"Blocked reading secret file `{raw_path}`."
    for cand in candidate_paths(raw_path, cwd):
        if is_secret_path(str(cand)):
            return f"Blocked reading secret file `{raw_path}`."
        try:
            resolved = cand.resolve(strict=False)
        except (OSError, RuntimeError):
            continue
        if is_secret_path(str(resolved)):
            return f"Blocked reading secret file `{raw_path}`."
    return None


def read_checked_file(
    raw_path: str, cwd: str, *, reject_truncated: bool = False
) -> tuple[str | None, str | None]:
    if not raw_path or raw_path == "-":
        return None, None
    deny = secret_path_reason(raw_path, cwd)
    if deny:
        return None, deny
    existing: list[Path] = []
    for cand in candidate_paths(raw_path, cwd):
        try:
            existing.append(cand.resolve(strict=True))
        except (OSError, RuntimeError):
            continue
    if not existing:
        return None, None
    parts: list[str] = []
    for resolved in existing:
        try:
            if not stat.S_ISREG(os.stat(resolved).st_mode):
                return None, None
            with open(resolved, encoding="utf-8", errors="replace") as fh:
                data = fh.read(MAX_BODY_FILE_BYTES + 1)
        except OSError:
            return None, None
        if len(data) > MAX_BODY_FILE_BYTES:
            if reject_truncated:
                return None, None
            data = data[:MAX_BODY_FILE_BYTES]
        parts.append(data)
    return "\n".join(parts), None


def pr_create_decision(args: list[str], cwd: str) -> tuple[str, str]:
    body_texts: list[str] = []
    body_files: list[str] = []
    for flag, val in iter_pflags(args, PR_CREATE_VALUE_FLAGS):
        if flag in ("--help", "-h"):
            return "allow", ""
        if flag in ("--body", "-b"):
            body_texts.append(val)
        elif flag in ("--body-file", "-F"):
            body_files.append(val)

    for bf in body_files:
        content, deny = read_checked_file(bf, cwd)
        if deny:
            return "deny", deny
        if content is not None:
            body_texts.append(content)

    if any(ISSUE_CLOSE_RE.search(text) for text in body_texts):
        return "allow", ""
    return (
        "force_ask",
        "PR is missing a closing issue reference (`Closes #<n>`). Create or link an issue via `github-projects` (`Closes #<n>`) or get human approval.",
    )


def norm_api_path(arg: str) -> str:
    path = re.sub(r"^https?://[^/\s'\"]+", "", arg.strip(), flags=re.IGNORECASE)
    path = re.split(r"[?#]", path, maxsplit=1)[0]
    if not path.strip("/"):
        return ""
    return posixpath.normpath("/" + path.lstrip("/"))


def gh_api_decision(args: list[str], cwd: str) -> tuple[str, str]:
    explicit: str | None = None
    has_body = has_pulls_target = has_merge_target = is_graphql = False
    file_refs: list[tuple[str, bool, bool]] = []  # (path, is_graphql_body, is_json_input)

    for flag, val in iter_pflags(args, GH_API_VALUE_FLAGS):
        if flag in ("--help", "-h"):
            return "allow", ""
        if flag in ("--method", "-X"):
            explicit = val.upper()
        elif flag in ("--field", "-F"):
            has_body = True
            key, sep, fval = val.partition("=")
            if sep and fval.startswith("@"):
                file_refs.append((fval[1:], key == "query", False))
        elif flag in ("--raw-field", "-f"):
            has_body = True
        elif flag == "--input":
            has_body = True
            file_refs.append((val, True, True))
        elif flag is None:
            norm = norm_api_path(val)
            has_pulls_target = has_pulls_target or bool(norm and RAW_PR_CREATE_ENDPOINT_RE.search(norm))
            has_merge_target = has_merge_target or bool(norm and GH_API_MERGE_RE.search(norm))
            is_graphql = is_graphql or norm.lower() in ("/graphql", "/api/graphql")

    for ref, _, _ in file_refs:
        deny = secret_path_reason(ref, cwd)
        if deny:
            return "deny", deny

    if has_merge_target or GH_API_MERGE_RE.search(" ".join(args)):
        return "force_ask", "Merging via `gh api` bypasses the Lane A gate; use `gh pr merge`."
    if any("createPullRequest" in arg for arg in args):
        return "force_ask", "Creating a PR via `gh api` bypasses the issue-link gate; use `gh pr create`."

    if is_graphql:
        for ref, is_gql_body, is_json_input in file_refs:
            if not is_gql_body:
                continue
            content, deny = read_checked_file(ref, cwd, reject_truncated=True)
            if deny:
                return "deny", deny
            if content is None:
                return "force_ask", f"Cannot verify GraphQL query source `{ref or '-'}` in `gh api`; human approval required."
            texts = [content]
            if is_json_input:
                try:
                    texts.append(json.dumps(json.loads(content)))
                except (json.JSONDecodeError, RecursionError, TypeError, ValueError):
                    pass
            if any(re.search(r"mergePullRequest|enablePullRequestAutoMerge", t) for t in texts):
                return "force_ask", "Merging via `gh api` bypasses the Lane A gate; use `gh pr merge`."
            if any("createPullRequest" in t for t in texts):
                return "force_ask", "Creating a PR via `gh api` bypasses the issue-link gate; use `gh pr create`."

    if has_pulls_target and (explicit == "POST" or (explicit is None and has_body)):
        return "force_ask", "Creating a PR via `gh api` bypasses the issue-link gate; use `gh pr create`."
    return "allow", ""


def curl_creates_pr(args: list[str]) -> bool:
    explicit: str | None = None
    has_data = has_get = has_pulls_target = False
    for flag, val in iter_pflags(args, CURL_VALUE_FLAGS):
        if flag in ("-X", "--request"):
            explicit = val.upper()
        elif flag in ("-G", "--get"):
            has_get = True
        elif flag in CURL_DATA_FLAGS:
            has_data = True
        elif flag in ("--url", None) and RAW_PR_CREATE_CURL_URL_RE.search(val):
            has_pulls_target = True
    return has_pulls_target and (explicit == "POST" or (explicit is None and has_data and not has_get))


def check_run_command(args: dict, cwd: str) -> None:
    cmd = str(args.get("CommandLine") or "")
    effective_cwd = str(args.get("Cwd") or cwd)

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
                cand = tok.removeprefix("@") if cmd_name == "curl" else tok
                if not tok.startswith("-") and is_secret_path(cand):
                    emit("deny", f"Blocked reading secret file `{cand}`.")
                if "=" in tok and not tok.startswith("/"):
                    val = tok.split("=", 1)[1]
                    if cmd_name == "curl":
                        val = val.removeprefix("@")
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
                    emit("force_ask", "Force-pushing without `--force-with-lease` requires human approval.")

    for tokens in command_segments(cmd):
        cmd_name, cmd_args = unwrapped_cmd(tokens)
        if cmd_name == "gh":
            api_sub, api_args = gh_split_subcmd(cmd_args, GH_API_VALUE_FLAGS, 1)
            if api_sub == ("api",):
                decision, reason = gh_api_decision(api_args, effective_cwd)
                if decision != "allow":
                    emit(decision, reason)
            pr_create_sub, pr_create_args = gh_split_subcmd(cmd_args, PR_CREATE_VALUE_FLAGS, 2)
            if pr_create_sub in (("pr", "create"), ("pr", "new")):
                decision, reason = pr_create_decision(pr_create_args, effective_cwd)
                if decision != "allow":
                    emit(decision, reason)
            pr_merge_sub, pr_merge_args = gh_split_subcmd(cmd_args, PR_MERGE_VALUE_FLAGS, 2)
            if pr_merge_sub == ("pr", "merge"):
                decision, reason = merge_decision(pr_merge_args, effective_cwd)
                if decision != "allow":
                    emit(decision, reason)
        elif cmd_name == "curl" and curl_creates_pr(cmd_args):
            emit("force_ask", "Creating a PR via `curl` bypasses the issue-link gate; use `gh pr create`.")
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
