"""Run only fixed mature-tool checks without accepting policy-supplied commands."""

from __future__ import annotations

import subprocess
import hashlib
import os
import re
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory
from typing import Any, Callable


FIXED_TOOLS = ("gitleaks", "reuse")
DEFAULT_TIMEOUT_SECONDS = 60


def run_fixed_tool(
    name: str,
    root: Path,
    *,
    locate: Callable[[str], str | None] = which,
    invoke: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    scope: str = "git",
    expected_sha256: str | None = None,
) -> dict[str, Any]:
    """Run one allow-listed tool and return redacted outcome metadata only."""
    if name not in FIXED_TOOLS:
        raise ValueError(f"unsupported fixed tool: {name}")
    executable = locate(name)
    if not executable:
        return {"name": name, "status": "UNAVAILABLE", "reason": "not-found"}
    if expected_sha256 is not None:
        if not Path(executable).is_file() or hashlib.sha256(Path(executable).read_bytes()).hexdigest() != expected_sha256:
            return {"name": name, "status": "UNTRUSTED", "reason": "binary-hash-mismatch"}

    with TemporaryDirectory(prefix="icarus-governance-") as directory:
        report_path = Path(directory) / "gitleaks.json"
        # Target code, allow-comments, environment and ignore files cannot disable rules.
        config_path = Path(directory) / "default.toml"
        config_path.write_text("[extend]\nuseDefault = true\n", encoding="utf-8")
        ignore_path = Path(directory) / ".gitleaksignore"
        ignore_path.write_text("", encoding="utf-8")
        if name == "gitleaks":
            if scope not in {"git", "export"}:
                raise ValueError("unsupported scanner scope")
            arguments = [
                executable, "dir" if scope == "export" else "detect",
                "--no-banner",
                "--redact",
                "--config", str(config_path),
                "--gitleaks-ignore-path", str(ignore_path),
                "--ignore-gitleaks-allow",
                "--report-format",
                "json",
                "--report-path",
                str(report_path),
            ]
            if scope == "export":
                arguments += ["--max-archive-depth", "3", "--max-decode-depth", "3", str(root)]
            else:
                arguments += ["--source", str(root), "--log-opts=--all"]
        else:
            arguments = [executable, "lint"]
        environment = {k: v for k, v in os.environ.items() if not k.startswith("GITLEAKS_")}
        try:
            version_result = invoke([executable, "version" if name == "gitleaks" else "--version"],
                                    cwd=directory, capture_output=True, text=True, check=False,
                                    timeout=timeout_seconds, shell=False, env=environment)
            version = version_result.stdout.strip()
            if version_result.returncode or not re.fullmatch(r"[A-Za-z0-9 ._+-]{1,100}", version):
                version = "NOT_VERIFIED"
            completed = invoke(
                arguments,
                cwd=root,
                capture_output=True,
                text=True,
                check=False,
                timeout=timeout_seconds,
                shell=False,
                env=environment,
            )
        except subprocess.TimeoutExpired:
            return {"name": name, "status": "TIMEOUT", "reason": "timeout"}
        except (OSError, UnicodeError):
            return {"name": name, "status": "ERROR", "reason": "execution-error"}

    executable_hash = (hashlib.sha256(Path(executable).read_bytes()).hexdigest()
                       if Path(executable).is_file() else None)
    if completed.returncode == 0:
        return {"name": name, "status": "PASS", "returnCode": 0,
                "version": version, "executableSha256": executable_hash, "scope": scope}
    return {
        "name": name,
        "status": "NONZERO",
        "returnCode": completed.returncode,
        "reason": "nonzero-exit",
    }
