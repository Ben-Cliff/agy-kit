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
PR_CREATE_VALUE_FLAGS = {
    "--title", "-t", "--base", "-B", "--head", "-H", "--assignee", "-a",
    "--label", "-l", "--milestone", "-m", "--project", "-p", "--reviewer", "-r",
    "--template", "-T", "--recover", "--body", "-b", "--body-file", "-F",
}
GH_API_VALUE_FLAGS = {
    "-H", "--header", "-q", "--jq", "-t", "--template", "--cache",
    "--hostname", "-p", "--preview", "-f", "--raw-field", "-F", "--field",
    "--input", "-X", "--method",
}
GH_API_BODY_FLAGS = {"-f", "--raw-field", "-F", "--field", "--input"}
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
SHELL_WRAPPERS = {"env", "command", "sudo", "nice", "nohup", "time", "xargs", "sh", "bash", "zsh", "dash"}
WRAPPER_VALUE_FLAGS = {"-u", "--unset", "-C", "--chdir", "-g", "-p", "-n", "--adjustment", "-I", "-L", "-P"}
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
        need_labels = release_yml_needs_labels(Path(root) / ".github" / "release.yml")
        if (ui_files or need_labels) and not problems:
            problems.extend(
                pr_metadata_problems(
                    pr_ref_from_merge_args(args),
                    repo_flags or [],
                    root,
                    ui_files=ui_files,
                    check_labels=need_labels,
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


def shell_script_arg(tokens: list[str]) -> str | None:
    i = 0
    while i < len(tokens):
        if re.match(r"^[A-Za-z_]\w*=.*$", tokens[i]):
            i += 1
            continue
        name = os.path.basename(tokens[i])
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
            i += 1
            while i < len(tokens) and tokens[i].startswith("-"):
                i += 2 if tokens[i] in WRAPPER_VALUE_FLAGS else 1
            continue
        return None
    return None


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
            depth, j = 1, i + 2
            while j < n and depth:
                if cmd[j] == "\\":
                    j += 1
                elif cmd[j] == "'":
                    end = cmd.find("'", j + 1)
                    j = n - 1 if end < 0 else end
                elif cmd[j] == '"':
                    j += 1
                    while j < n and cmd[j] != '"':
                        j += 2 if cmd[j] == "\\" else 1
                elif cmd[j] == "(":
                    depth += 1
                elif cmd[j] == ")":
                    depth -= 1
                j += 1
            out.append(cmd[i + 2 : j - 1 if depth == 0 else j])
            i = j
            continue
        i += 1
    return out


def command_segments(cmd: str, _depth: int = 0) -> list[list[str]]:
    """Split a shell command preserving quotes and unwrapping `sh -c` scripts and substitutions."""
    if _depth > 4:
        return []
    try:
        lex = shlex.shlex(cmd, posix=True, punctuation_chars=";&|()\n")
        lex.whitespace = " \t\r"
        lex.whitespace_split = True
        lex.commenters = ""
        tokens = list(lex)
    except ValueError:
        return segments(cmd)
    out: list[list[str]] = []
    cur: list[str] = []
    seps = {";", "&&", "||", "|", "&", "\n", "(", ")"}
    for tok in tokens:
        if tok in seps:
            if cur:
                out.append(cur)
                cur = []
        else:
            cur.append(tok)
    if cur:
        out.append(cur)
    expanded: list[list[str]] = []
    for seg in out:
        expanded.append(seg)
        script = shell_script_arg(seg)
        if script:
            expanded.extend(command_segments(script, _depth + 1))
    for sub in substitutions(cmd):
        expanded.extend(command_segments(sub, _depth + 1))
    return expanded


def pr_create_decision(args: list[str], cwd: str) -> tuple[str, str]:
    body_texts: list[str] = []
    body_files: list[str] = []
    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "--":
            break
        if arg in ("--help", "-h"):
            return "allow", ""
        if arg in ("--body", "-b") and i + 1 < len(args):
            body_texts.append(args[i + 1])
            i += 2
            continue
        if arg.startswith("--body="):
            body_texts.append(arg.split("=", 1)[1])
            i += 1
            continue
        if arg.startswith("-b") and len(arg) > 2:
            body_texts.append(arg[2:])
            i += 1
            continue
        if arg in ("--body-file", "-F") and i + 1 < len(args):
            body_files.append(args[i + 1])
            i += 2
            continue
        if arg.startswith("--body-file="):
            body_files.append(arg.split("=", 1)[1])
            i += 1
            continue
        if arg.startswith("-F") and len(arg) > 2:
            body_files.append(arg[2:])
            i += 1
            continue
        if arg in PR_CREATE_VALUE_FLAGS and i + 1 < len(args):
            i += 2
            continue
        i += 1

    for bf in body_files:
        if bf == "-":
            continue
        path = Path(bf) if os.path.isabs(bf) else Path(cwd) / bf
        if is_secret_path(bf) or is_secret_path(str(path)):
            return "deny", f"Blocked reading secret file `{bf}`."
        try:
            resolved = path.resolve(strict=True)
        except OSError:
            continue
        if is_secret_path(str(resolved)):
            return "deny", f"Blocked reading secret file `{bf}`."
        try:
            st = os.stat(resolved)
            if stat.S_ISREG(st.st_mode):
                with open(resolved, encoding="utf-8", errors="replace") as fh:
                    body_texts.append(fh.read(MAX_BODY_FILE_BYTES))
        except OSError:
            continue

    if any(ISSUE_CLOSE_RE.search(text) for text in body_texts):
        return "allow", ""
    return (
        "force_ask",
        "PR is missing a closing issue reference (`Closes #<n>`). Create or link an issue via `github-projects` (`Closes #<n>`) or get human approval.",
    )


def gh_api_creates_pr(args: list[str]) -> bool:
    if any("createPullRequest" in arg for arg in args):
        return True
    explicit: str | None = None
    has_body = False
    has_pulls_target = False
    end_flags = False
    i = 0
    while i < len(args):
        arg = args[i]
        if not end_flags and arg == "--":
            end_flags = True
            i += 1
            continue
        if not end_flags and arg in ("-X", "--method") and i + 1 < len(args):
            explicit = args[i + 1].upper()
            i += 2
            continue
        if not end_flags and arg.startswith("--method="):
            explicit = arg.split("=", 1)[1].upper()
            i += 1
            continue
        if not end_flags and arg.startswith("-X") and len(arg) > 2:
            explicit = arg[2:].upper()
            i += 1
            continue
        if not end_flags and (
            arg in GH_API_BODY_FLAGS
            or any(arg.startswith(f + "=") for f in GH_API_BODY_FLAGS if f.startswith("--"))
            or (len(arg) > 2 and arg[:2] in ("-f", "-F"))
        ):
            has_body = True
            i += 2 if arg in GH_API_BODY_FLAGS else 1
            continue
        if not end_flags and arg in GH_API_VALUE_FLAGS and i + 1 < len(args):
            i += 2
            continue
        if not end_flags and arg.startswith("-"):
            i += 1
            continue
        if RAW_PR_CREATE_ENDPOINT_RE.search(arg):
            has_pulls_target = True
        i += 1
    return has_pulls_target and (explicit == "POST" or (explicit is None and has_body))


def curl_creates_pr(args: list[str]) -> bool:
    explicit: str | None = None
    has_data = False
    has_get = False
    has_pulls_target = False
    end_flags = False
    i = 0
    while i < len(args):
        arg = args[i]
        if not end_flags and arg == "--":
            end_flags = True
            i += 1
            continue
        if not end_flags and arg in ("-X", "--request") and i + 1 < len(args):
            explicit = args[i + 1].upper()
            i += 2
            continue
        if not end_flags and arg.startswith("--request="):
            explicit = arg.split("=", 1)[1].upper()
            i += 1
            continue
        if not end_flags and arg.startswith("-X") and len(arg) > 2:
            explicit = arg[2:].upper()
            i += 1
            continue
        if not end_flags and arg in ("-G", "--get"):
            has_get = True
            i += 1
            continue
        if not end_flags and arg == "--url" and i + 1 < len(args):
            if RAW_PR_CREATE_CURL_URL_RE.search(args[i + 1]):
                has_pulls_target = True
            i += 2
            continue
        if not end_flags and arg.startswith("--url="):
            if RAW_PR_CREATE_CURL_URL_RE.search(arg.split("=", 1)[1]):
                has_pulls_target = True
            i += 1
            continue
        if not end_flags and (
            arg in CURL_DATA_FLAGS
            or any(arg.startswith(f + "=") for f in CURL_DATA_FLAGS if f.startswith("--"))
            or (len(arg) > 2 and arg[:2] in ("-d", "-F"))
        ):
            has_data = True
            i += 2 if arg in CURL_DATA_FLAGS else 1
            continue
        if not end_flags and arg in CURL_VALUE_FLAGS and i + 1 < len(args):
            i += 2
            continue
        if not end_flags and arg.startswith("-"):
            i += 1
            continue
        if RAW_PR_CREATE_CURL_URL_RE.search(arg):
            has_pulls_target = True
        i += 1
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
            gh_tokens = ["gh", *cmd_args]
            gh_args = gh_subcommand(gh_tokens)
            if gh_args[:2] == ["pr", "create"]:
                decision, reason = pr_create_decision(gh_args[2:], effective_cwd)
                if decision != "allow":
                    emit(decision, reason)
            if gh_args[:2] == ["pr", "merge"]:
                emit(*merge_decision(gh_args[2:], effective_cwd, gh_repo_flags(gh_tokens)))
            if gh_args[:1] == ["api"]:
                if re.search(
                    r"pulls/\d+/merge|mergePullRequest|enablePullRequestAutoMerge", " ".join(gh_args)
                ):
                    emit("force_ask", "Merging via `gh api` bypasses the Lane A gate; use `gh pr merge`.")
                if gh_api_creates_pr(gh_args[1:]):
                    emit("force_ask", "Creating a PR via `gh api` bypasses the issue-link gate; use `gh pr create`.")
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
