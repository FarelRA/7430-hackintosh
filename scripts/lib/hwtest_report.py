"""Summary and report files for the hardware test."""
from __future__ import annotations

import json
import time

from .hwtest_common import HWTEST_OUT, Context


def write_reports(ctx: Context) -> dict[str, int]:
    counts: dict[str, int] = {}
    for result in ctx.results:
        counts[result["status"]] = counts.get(result["status"], 0) + 1

    print("\n" + "=" * 60)
    print("Summary: " + ", ".join(f"{key} {value}"
                                  for key, value in sorted(counts.items())))

    HWTEST_OUT.mkdir(parents=True, exist_ok=True)
    (HWTEST_OUT / "report.json").write_text(json.dumps(ctx.results, indent=2))
    with open(HWTEST_OUT / "report.md", "w") as handle:
        handle.write(f"# 7430 hardware test\n\n"
                     f"{time.strftime('%Y-%m-%d %H:%M:%S')}\n\n")
        handle.write("| Status | Section | Check | Detail |\n|---|---|---|---|\n")
        for result in ctx.results:
            detail = result["detail"].replace("|", "\\|")
            handle.write(f"| {result['status']} | {result['section']} | "
                         f"{result['name']} | {detail} |\n")
        handle.write("\n## Summary\n\n")
        for key, value in sorted(counts.items()):
            handle.write(f"- {key}: {value}\n")
    print(f"Report: {HWTEST_OUT / 'report.md'}")
    return counts
