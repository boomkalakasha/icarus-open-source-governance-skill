"""Scan a candidate current tree and optional reachable Git history for public-risk markers."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from validate import parse_minimal_yaml


DEFAULT_RULES = {
    "private-key": r"-----BEGIN (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----",
    "aws-access-key": r"\bAKIA[0-9A-Z]{16}\b",
    "github-token": r"\b(?:gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,})\b",
    "bearer-token": r"\bBearer\s+[A-Za-z0-9._~+/=-]{24,}\b",
    "generic-secret-assignment": (
        r"\b(?:[a-z0-9]+[_-])*(?:api[_-]?key|secret|token|password)"
        r"(?:[_-][a-z0-9]+)*\b['\"]?\s*[:=]\s*"
        r"(?:'[^'\r\n]{4,}'|\"[^\"\r\n]{4,}\"|[A-Za-z0-9_~+/=!@#$%^&*.-]{8,})"
    ),
    "credential-in-url": r"://[^/\s:@]+:[^@\s/]{4,}@",
    "gitlab-token": r"\bglpat-[A-Za-z0-9_-]{16,}\b",
    "personal-phone-cn": r"(?<![A-Za-z0-9])1[3-9]\d{9}(?![A-Za-z0-9])",
    "personal-id-cn": r"(?<![A-Za-z0-9])[1-9]\d{5}(?:18|19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx](?![A-Za-z0-9])",
    "confidential-marking": r"(?im)^\s*(?:保密等级\s*[:：]\s*(?:机密|秘密|内部)|(?:机密|商业秘密|内部专用)\s*[:：]|CONFIDENTIAL\b|PROPRIETARY\b)",
    "private-ipv4": (
        r"\b(?:10\.(?:25[0-5]|2[0-4]\d|1?\d?\d)\.(?:25[0-5]|2[0-4]\d|1?\d?\d)\.(?:25[0-5]|2[0-4]\d|1?\d?\d)"
        r"|192\.168\.(?:25[0-5]|2[0-4]\d|1?\d?\d)\.(?:25[0-5]|2[0-4]\d|1?\d?\d)"
        r"|172\.(?:1[6-9]|2\d|3[0-1])\.(?:25[0-5]|2[0-4]\d|1?\d?\d)\.(?:25[0-5]|2[0-4]\d|1?\d?\d))\b"
    ),
    "private-domain": r"\b[a-z0-9.-]+\.(?:internal|corp|lan)\b",
}
SKIP_PARTS = {".git", ".venv", "__pycache__", ".pytest_cache"}
MAX_TEXT_BYTES = 2_000_000


@dataclass(frozen=True)
class Finding:
    scope: str
    location: str
    line: int
    rule: str


def compile_rules(extra_patterns: list[str]) -> list[tuple[str, re.Pattern[str]]]:
    rules = list(DEFAULT_RULES.items()) + [(f"custom-{index}", item) for index, item in enumerate(extra_patterns, start=1)]
    compiled = []
    for name, source in rules:
        try:
            compiled.append((name, re.compile(source, re.IGNORECASE)))
        except re.error as exc:
            raise ValueError(f"invalid {name} regular expression: {exc}") from exc
    return compiled


def findings_for_text(scope: str, location: str, source: str, rules: list[tuple[str, re.Pattern[str]]]) -> list[Finding]:
    findings: list[Finding] = []
    for number, line in enumerate(source.splitlines(), start=1):
        for name, pattern in rules:
            if pattern.search(line):
                findings.append(Finding(scope, location, number, name))
    return findings


def read_text(path: Path) -> str | None:
    if path.stat().st_size > MAX_TEXT_BYTES:
        return None
    raw = path.read_bytes()
    return decode_text(raw)


def decode_text(raw: bytes) -> str | None:
    """Unknown bytes remain a coverage gap; never lossy-decode them as safe."""
    try:
        encoding = "utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
        source = raw.decode(encoding, errors="strict")
        return None if "\x00" in source else source
    except UnicodeError:
        return None


def structured_text(source: str, location: str) -> str:
    """Decode JSON escapes independent of filename; ambiguous JSON fails closed."""
    stripped = source.lstrip()
    json_array = re.match(r'^\[\s*(?:[\[{"\d-]|true\b|false\b|null\b|\])', stripped)
    if not (location.lower().endswith(".json") or stripped.startswith("{") or json_array):
        return source
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate-json-key")
            result[key] = value
        return result
    value = json.loads(source, object_pairs_hook=unique,
                       parse_constant=lambda _: (_ for _ in ()).throw(ValueError("nonfinite-json")))
    return source + "\n" + json.dumps(value, ensure_ascii=False, allow_nan=False)


def scan_current_tree(root: Path, rules: list[tuple[str, re.Pattern[str]]], include_generated: bool) -> tuple[list[Finding], int]:
    findings: list[Finding] = []
    files = 0
    def read_error(error):
        findings.append(Finding("current-tree", str(Path(error.filename).relative_to(root)), 0,
                                "unscanned-directory-read-error"))
    def paths():
        for current, dirs, names in os.walk(root, followlinks=False, onerror=read_error):
            for name in list(dirs):
                path = Path(current) / name
                if name in SKIP_PARTS or (not include_generated and name == "dist"):
                    dirs.remove(name)
                elif path.is_symlink() or path.is_junction():
                    findings.append(Finding("current-tree", path.relative_to(root).as_posix(), 0,
                                            "unscanned-linked-directory"))
                    dirs.remove(name)
            for name in names:
                yield Path(current) / name
    for path in paths():
        relative = path.relative_to(root)
        if any(part in SKIP_PARTS for part in relative.parts):
            continue
        if not include_generated and "dist" in relative.parts:
            continue
        if path.is_symlink() or not path.resolve().is_relative_to(root.resolve()):
            findings.append(Finding("current-tree", relative.as_posix(), 0, "unscanned-linked-file"))
            continue
        if path.is_dir():
            continue
        if not path.is_file():
            findings.append(Finding("current-tree", relative.as_posix(), 0, "unscanned-special-file"))
            continue
        try:
            source = read_text(path)
        except OSError:
            findings.append(Finding("current-tree", relative.as_posix(), 0, "unscanned-unreadable-file"))
            continue
        if source is None:
            findings.append(Finding("current-tree", relative.as_posix(), 0, "unscanned-size-encoding-or-binary"))
            continue
        files += 1
        try:
            source = structured_text(source, relative.as_posix())
        except (ValueError, TypeError, RecursionError):
            findings.append(Finding("current-tree", relative.as_posix(), 0, "unscanned-invalid-structured-content"))
            continue
        findings.extend(findings_for_text("current-tree-name", relative.as_posix(), relative.as_posix(), rules))
        findings.extend(findings_for_text("current-tree", relative.as_posix(), source, rules))
    return findings, files


def git(root: Path, *args: str) -> str:
    result = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip() or "git command failed")
    return result.stdout


def scan_history(root: Path, rules: list[tuple[str, re.Pattern[str]]]) -> tuple[list[Finding], int, int]:
    git(root, "rev-parse", "--is-inside-work-tree")
    commits = [line for line in git(root, "rev-list", "--all").splitlines() if line]
    findings: list[Finding] = []
    seen_blob_ids: set[str] = set()
    text_blobs = 0
    for commit in commits:
        metadata = git(root, "show", "-s", "--format=%H%n%an%n%ae%n%cn%n%ce%n%B", commit)
        findings.extend(findings_for_text("history-metadata", commit, metadata, rules))
        for entry in git(root, "ls-tree", "-r", "-z", commit).split("\0"):
            if "\t" not in entry:
                continue
            metadata_part, relative = entry.split("\t", 1)
            fields = metadata_part.split()
            if len(fields) != 3:
                continue
            if fields[1] != "blob" or fields[0] not in {"100644", "100755"}:
                findings.append(Finding("history", f"{commit}:{relative}", 0, "unscanned-history-nonregular-file"))
                continue
            if not relative or any(part in SKIP_PARTS for part in Path(relative).parts):
                continue
            blob_id = fields[2]
            if blob_id in seen_blob_ids:
                continue
            seen_blob_ids.add(blob_id)
            result = subprocess.run(
                ["git", "cat-file", "blob", blob_id],
                cwd=root,
                capture_output=True,
                check=False,
            )
            if result.returncode != 0 or len(result.stdout) > MAX_TEXT_BYTES or b"\x00" in result.stdout:
                # BOM UTF-16 is text; everything else must be explicitly incomplete.
                if result.returncode != 0 or len(result.stdout) > MAX_TEXT_BYTES:
                    findings.append(Finding("history", f"{commit}:{relative}", 0, "unscanned-history-read-or-size"))
                    continue
            source = decode_text(result.stdout)
            if source is None:
                findings.append(Finding("history", f"{commit}:{relative}", 0, "unscanned-history-encoding-or-binary"))
                continue
            text_blobs += 1
            try:
                source = structured_text(source, relative)
            except (ValueError, TypeError, RecursionError):
                findings.append(Finding("history", f"{commit}:{relative}", 0, "unscanned-history-structured-content"))
                continue
            findings.extend(findings_for_text("history-name", f"{commit}:{relative}", relative, rules))
            findings.extend(findings_for_text("history", f"{commit}:{relative}", source, rules))
    return findings, len(commits), text_blobs


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--history", action="store_true", help="also scan every local reachable commit and metadata")
    parser.add_argument("--include-generated", action="store_true", help="include dist/ files in the current-tree scan")
    parser.add_argument("--pattern", action="append", default=[], help="additional case-insensitive regular expression")
    parser.add_argument("--config", type=Path, help="load privacy.forbiddenPatterns and scanReachableHistory from a small YAML config")
    args = parser.parse_args()
    root = args.root.resolve()
    if not root.is_dir():
        print(f"ERROR: root does not exist: {root}")
        return 2
    config_patterns: list[str] = []
    scan_reachable_history = args.history
    if args.config:
        config_path = args.config if args.config.is_absolute() else root / args.config
        try:
            privacy = parse_minimal_yaml(config_path).get("privacy", {})
        except (OSError, ValueError) as exc:
            print(f"ERROR: could not read configuration: {exc}")
            return 2
        if not isinstance(privacy, dict) or not isinstance(privacy.get("forbiddenPatterns", []), list):
            print("ERROR: privacy.forbiddenPatterns must be a list")
            return 2
        config_patterns = privacy["forbiddenPatterns"]
        if not all(isinstance(pattern, str) for pattern in config_patterns):
            print("ERROR: privacy.forbiddenPatterns must contain only strings")
            return 2
        scan_reachable_history = scan_reachable_history or privacy.get("scanReachableHistory") is True
    try:
        rules = compile_rules([*args.pattern, *config_patterns])
    except ValueError as exc:
        print(f"ERROR: {exc}")
        return 2
    if args.config:
        print(f"PASS: configuration loaded ({len(config_patterns)} custom pattern(s))")
    findings, file_count = scan_current_tree(root, rules, args.include_generated)
    print(f"SCANNED: current tree ({file_count} text file(s)); excluded directory names: {','.join(sorted(SKIP_PARTS))}" +
          ("" if args.include_generated else "; generated dist excluded"))
    if scan_reachable_history:
        try:
            history_findings, commit_count, blob_count = scan_history(root, rules)
        except RuntimeError as exc:
            print(f"ERROR: reachable history could not be scanned: {exc}")
            return 2
        findings.extend(history_findings)
        print(f"PASS: reachable history scanned ({commit_count} commit(s), {blob_count} unique text blob(s))")
    if findings:
        print("HOLD: configured risks or incomplete coverage; this diagnostic cannot authorize publication")
        for finding in findings:
            print(f"FAIL: {finding.scope}:{finding.location}:{finding.line}:{finding.rule}")
        return 1
    print("PASS: no configured public-risk markers found")
    print("BOUNDARY: marker coverage only; all publication content still needs signed content review")
    return 0


if __name__ == "__main__":
    sys.exit(main())
