# AGY Dynamic Workflow: Parallel Changed-File Review
# Run in Antigravity App or CLI with:
#   /run-workflow Run workflows/parallel-pr-review.py
#
# Uses Antigravity's built-in Dynamic Workflow runtime (phase, agent, parallel, log).

phase("Discover changed files")
changed_files = await agent(
    "Run `git diff --name-only origin/main...HEAD` (or `git diff --name-only` if on main) "
    "and return the list of non-lockfile source file paths.",
    schema={"type": "array", "items": {"type": "string"}},
    role="Discover diff",
    type_name="research",
    model="flash",
)

if not changed_files:
    log("No changed files found to review.")
else:
    phase("Parallel ponytail review")
    verdicts = await parallel(
        changed_files,
        lambda path: agent(
            f"Inspect the git diff and surrounding callers for `{path}` using the `ponytail-review` rubric "
            "(bugs, security/data loss, scale, missing tests, bloat). Return a concise JSON verdict.",
            schema={
                "type": "object",
                "properties": {
                    "file": {"type": "string"},
                    "status": {"type": "string", "enum": ["SHIP", "SHOULD_FIX", "MUST_FIX"]},
                    "summary": {"type": "string"},
                },
                "required": ["file", "status", "summary"],
            },
            role=f"Review {path}",
            type_name="research",
            model="flash",
        ),
    )

    phase("Summary")
    for item in verdicts:
        log(f"[{item['status']}] {item['file']}: {item['summary']}")
