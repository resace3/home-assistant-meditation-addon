#!/usr/bin/env python3
"""Small repository-specific static security guardrail."""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "meditation" / "app"
FRONTEND = ROOT / "meditation" / "frontend" / "src"


def main() -> int:
    findings: list[str] = []
    for path in APP.rglob("*.py"):
        source = path.read_text(encoding="utf-8")
        try:
            tree = ast.parse(source, filename=str(path))
        except SyntaxError as error:
            findings.append(f"{path.relative_to(ROOT)}: syntax error: {error}")
            continue
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id in {"eval", "exec"}
            ):
                findings.append(
                    f"{path.relative_to(ROOT)}:{node.lineno}: forbidden {node.func.id}()"
                )
            if isinstance(node, ast.Call):
                for keyword in node.keywords:
                    if (
                        keyword.arg == "shell"
                        and isinstance(keyword.value, ast.Constant)
                        and keyword.value.value is True
                    ):
                        findings.append(
                            f"{path.relative_to(ROOT)}:{node.lineno}: subprocess shell=True"
                        )
        if re.search(r"allow_origins\s*=\s*\[\s*['\"]\*['\"]\s*\]", source):
            findings.append(f"{path.relative_to(ROOT)}: wildcard CORS origin")
        if re.search(
            r"(?i)(supervisor_token|authorization).{0,30}(print|log|response)", source
        ):
            findings.append(
                f"{path.relative_to(ROOT)}: review possible token logging/exposure"
            )

    frontend_patterns = {
        "dangerouslySetInnerHTML": re.compile(r"dangerouslySetInnerHTML"),
        "innerHTML": re.compile(r"\.innerHTML\s*="),
        "eval": re.compile(r"\beval\s*\("),
        "new Function": re.compile(r"\bnew\s+Function\s*\("),
        "absolute API URL": re.compile(r"https?://[^'\"]+/api/"),
    }
    for path in FRONTEND.rglob("*") if FRONTEND.exists() else ():
        if path.suffix not in {".ts", ".tsx", ".js", ".jsx"}:
            continue
        source = path.read_text(encoding="utf-8")
        for label, pattern in frontend_patterns.items():
            if pattern.search(source):
                findings.append(f"{path.relative_to(ROOT)}: forbidden/review {label}")

    config = (ROOT / "meditation" / "config.yaml").read_text(encoding="utf-8")
    for forbidden in (
        "hassio_api: true",
        "host_network: true",
        "full_access: true",
        "privileged:",
        "docker_api: true",
    ):
        if forbidden in config:
            findings.append(
                f"meditation/config.yaml: unnecessary permission {forbidden}"
            )

    if findings:
        print("Security guardrail failed:", file=sys.stderr)
        for finding in findings:
            print(f"- {finding}", file=sys.stderr)
        return 1
    print("Security guardrail passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
