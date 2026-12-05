#!/usr/bin/env python3
"""Turns Kotlin/Gradle/JUnit failures in a build log into GitHub annotations + a short summary file."""
import os
import re
import sys

log_path = sys.argv[1] if len(sys.argv) > 1 else "build.log"
out_path = sys.argv[2] if len(sys.argv) > 2 else "build-errors.txt"
workspace = os.environ.get("GITHUB_WORKSPACE", "")
try:
    lines = open(log_path, encoding="utf-8", errors="replace").read().splitlines()
except FileNotFoundError:
    sys.exit(0)

kotlin = re.compile(r"^e: (?:file://)?(/[^:]+\.kts?):(\d+):(\d+) (.*)$")
errors, others = [], []
for ln in lines:
    m = kotlin.match(ln)
    if m:
        path, line, col, msg = m.groups()
        rel = path.replace(workspace + "/", "") if workspace else path
        errors.append((rel, line, col, msg))
    elif re.search(r"(FAILED|What went wrong|AAPT|error:|Exception|> .*failed)", ln):
        others.append(ln.strip())

kinds = ["error"] * 10 + ["warning"] * 10 + ["notice"] * 10
for kind, (rel, line, col, msg) in zip(kinds, errors):
    print(f"::{kind} file={rel},line={line},col={col}::{msg}")
with open(out_path, "w", encoding="utf-8") as fh:
    for rel, line, col, msg in errors:
        fh.write(f"{rel}:{line}:{col} {msg}\n")
    fh.write("\n--- other failure lines ---\n")
    for o in others[:80]:
        fh.write(o + "\n")
    fh.write("\n--- log tail ---\n")
    fh.write("\n".join(lines[-150:]))
print(f"kotlin errors: {len(errors)}")
