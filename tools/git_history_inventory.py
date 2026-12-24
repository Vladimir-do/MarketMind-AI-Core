"""Read-only per-parent audit evidence for a frozen Git ref snapshot.

Line matches against the chosen baseline are lexical, not proof of equivalence.
No changed source text or authors' contact data are written to the report.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from functools import lru_cache
from pathlib import Path


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", *args])


def refs(*prefixes: str) -> dict[str, str]:
    output = git("for-each-ref", "--format=%(refname) %(objectname)", *prefixes).decode()
    return dict(line.split(" ", 1) for line in output.splitlines() if not line.startswith("refs/remotes/origin/HEAD "))


@lru_cache(maxsize=1024)
def baseline_lines(baseline: str, path: str) -> frozenset[bytes]:
    result = subprocess.run(["git", "show", f"{baseline}:{path}"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    if result.returncode:
        return frozenset()
    return frozenset(line.strip() for line in result.stdout.splitlines() if line.strip())


def assess_diff(old: str, new: str, baseline: str, detail: bool = False) -> dict:
    patch = git(
        "-c", "core.quotePath=false", "diff", "--no-ext-diff", "--no-renames", "--no-color", "--unified=0", old, new
    )
    files = git("diff", "--no-renames", "--name-only", "-z", old, new).decode().split("\0")
    paths = [path for path in files if path]
    counts = {
        "hunks": 0,
        "added": 0,
        "removed": 0,
        "added_nonblank": 0,
        "added_nonblank_present": 0,
        "removed_nonblank": 0,
        "removed_nonblank_present": 0,
        "binary_sections": 0,
    }
    path = ""
    old_path = ""
    lines: frozenset[bytes] = frozenset()
    in_hunk = False
    hunk_rows: list[list[int]] = []
    path_indices = {path: idx for idx, path in enumerate(paths)}
    current_row: list[int] | None = None
    for line in patch.splitlines():
        if line.startswith(b"diff --git "):
            in_hunk = False
            path = old_path = ""
            current_row = None
        elif not in_hunk and line.startswith(b"--- a/"):
            old_path = line[6:].decode().rstrip("\t")
        elif not in_hunk and line.startswith(b"+++ "):
            path = line[6:].decode().rstrip("\t") if line.startswith(b"+++ b/") else old_path
            lines = baseline_lines(baseline, path)
        elif line.startswith(b"@@ "):
            counts["hunks"] += 1
            in_hunk = True
            if detail:
                match = re.match(rb"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", line)
                if match is None or path not in path_indices:
                    raise ValueError(f"Unmapped hunk in {new} path {path!r}")
                a, ac, b, bc = match.groups()
                current_row = [path_indices[path], int(a), int(ac or 1), int(b), int(bc or 1), 0, 0, 0, 0]
                hunk_rows.append(current_row)
        elif line.startswith(b"Binary files "):
            counts["binary_sections"] += 1
        elif in_hunk and line[:1] in (b"+", b"-"):
            kind = "added" if line.startswith(b"+") else "removed"
            counts[kind] += 1
            value = line[1:].strip()
            if value:
                counts[f"{kind}_nonblank"] += 1
                counts[f"{kind}_nonblank_present"] += int(value in lines)
                if current_row is not None:
                    offset = 5 if kind == "added" else 7
                    current_row[offset] += 1
                    current_row[offset + 1] += int(value in lines)
    return {
        "parent": old,
        "patch_sha256": hashlib.sha256(patch).hexdigest(),
        "patch_bytes": len(patch),
        "paths": paths,
        **counts,
        **({"hunk_rows": hunk_rows} if detail else {}),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--hunk-output", type=Path, help="Compact per-hunk lexical evidence")
    args = parser.parse_args()
    baseline = git("rev-parse", args.baseline).decode().strip()
    snapshot = refs("refs/remotes/origin", "refs/audit/pr")
    synthetic = refs("refs/audit/merge")
    if not snapshot:
        raise SystemExit("No remote branch or fetched PR head refs")
    tips = sorted(set(snapshot.values()))
    commits = git("rev-list", "--topo-order", "--reverse", *tips).decode().splitlines()
    all_commits = git("rev-list", "--topo-order", "--reverse", *tips, *synthetic.values()).decode().splitlines()
    empty = subprocess.check_output(["git", "hash-object", "-t", "tree", "-w", "--stdin"], input=b"").decode().strip()
    records = []
    for sha in all_commits:
        fields = git("show", "-s", "--format=%P%x00%s", sha).decode().rstrip("\n").split("\0", 1)
        parents = fields[0].split()
        records.append(
            {
                "sha": sha,
                "subject": fields[1],
                "scope": "history" if sha in commits else "synthetic_merge_only",
                "parents": parents,
                "comparisons": [
                    assess_diff(parent, sha, baseline, bool(args.hunk_output)) for parent in parents or [empty]
                ],
            }
        )
    result = {
        "baseline": baseline,
        "refs": snapshot,
        "synthetic_merge_refs": synthetic,
        "history_count": len(commits),
        "including_merge_refs_count": len(all_commits),
        "method": "Git per-parent zero-context patch; nonblank stripped line membership in same baseline path; "
        "not semantic proof, no manual-review status inferred",
        "commits": records,
    }
    if args.hunk_output:
        evidence = {
            "baseline_tree": git("rev-parse", baseline + "^{tree}").decode().strip(),
            "columns": [
                "path_index",
                "old_start",
                "old_count",
                "new_start",
                "new_count",
                "added_nonblank",
                "added_present",
                "removed_nonblank",
                "removed_present",
            ],
            "method": "Each textual Git hunk, line membership against the same path; not semantic equivalence.",
            "refs": snapshot,
            "synthetic_merge_refs": synthetic,
            "commits": [
                {
                    "sha": record["sha"],
                    "scope": record["scope"],
                    "comparisons": [
                        {
                            "parent": row["parent"],
                            "paths": row["paths"],
                            "binary_sections": row["binary_sections"],
                            "patch_sha256": row["patch_sha256"],
                            "hunks": row.pop("hunk_rows"),
                        }
                        for row in record["comparisons"]
                    ],
                }
                for record in records
            ],
        }
        args.hunk_output.write_text(
            json.dumps(evidence, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8"
        )
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"{len(commits)} unique history commits; {len(all_commits)} with merge refs; {sum(len(r['comparisons']) for r in records)} parent comparisons"
    )


if __name__ == "__main__":
    main()
