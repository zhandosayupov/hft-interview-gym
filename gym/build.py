"""Run CMake presets (configure/build/test/bench) for a session and summarise output.

The interviewer uses this to *observe* the candidate's build. It never edits code.
"""
from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
import tempfile
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .session import (has_real_tests, session_lock, solution_digest, tests_digest,
                      update_state)
from .workspace import Workspace

PRESETS = ("asan", "tsan", "release", "debug")
TIMEOUTS = {"configure": 300, "build": 300, "test": 180, "bench": 120}
TAIL_CHARS = 6000
DIGEST_TAIL_CHARS = 3500

_CTEST_SUMMARY = re.compile(r"(\d+)% tests passed, (\d+) tests failed out of (\d+)")
_SANITIZER = re.compile(
    r"(ERROR: AddressSanitizer|runtime error:|WARNING: ThreadSanitizer|ERROR: LeakSanitizer)"
)
_FAILED_TEST = re.compile(r"^\s*\d+ - (.+?) \(([^()]*)\)", re.MULTILINE)
_COMPILER_DIAG = re.compile(r"^[^\s:][^:]*:\d+:\d+: (error|warning): ", re.MULTILINE)


class BuildBusy(RuntimeError):
    """Another process (pad, CLI or MCP server) is building this session."""


@dataclass
class StepResult:
    step: str
    command: list[str]
    returncode: int | None
    duration_s: float
    output_tail: str
    timed_out: bool = False

    @property
    def ok(self) -> bool:
        return self.returncode == 0 and not self.timed_out


@dataclass
class RunSummary:
    session_id: str
    preset: str
    ok: bool
    steps: list[StepResult] = field(default_factory=list)
    tests_passed: int | None = None
    tests_total: int | None = None
    compiler_errors: int = 0
    compiler_warnings: int = 0
    sanitizer_reports: list[str] = field(default_factory=list)
    failed_tests: list[str] = field(default_factory=list)
    first_errors: list[str] = field(default_factory=list)
    solution_sha: str = ""

    def digest(self) -> dict:
        """What an interviewer needs, without passing logs: about 1 KB when green."""
        bad = next((s for s in self.steps if not s.ok), None)
        d = {
            "preset": self.preset, "ok": self.ok,
            "failed_step": bad.step if bad else None,
            "timed_out": bool(bad and bad.timed_out),
            "tests_passed": self.tests_passed, "tests_total": self.tests_total,
            "failed_tests": self.failed_tests, "first_errors": self.first_errors,
            "compiler_errors": self.compiler_errors,
            "compiler_warnings": self.compiler_warnings,
            "sanitizer_reports": self.sanitizer_reports,
            "duration_s": round(sum(s.duration_s for s in self.steps), 2),
        }
        if bad:
            d["output_tail"] = tail(bad.output_tail, DIGEST_TAIL_CHARS)
        return d

    def to_dict(self) -> dict:
        d = asdict(self)
        for s in d["steps"]:
            s["ok"] = s["returncode"] == 0 and not s["timed_out"]
        return d

    def brief(self) -> dict:
        return {
            "preset": self.preset,
            "ok": self.ok,
            "failed_step": next((s.step for s in self.steps if not s.ok), None),
            "tests_passed": self.tests_passed,
            "tests_total": self.tests_total,
            "compiler_errors": self.compiler_errors,
            "compiler_warnings": self.compiler_warnings,
            "sanitizer_reports": len(self.sanitizer_reports),
            "failed_tests": self.failed_tests,
            "solution_sha": self.solution_sha,
            "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }


def tail(text: str, n: int = TAIL_CHARS) -> str:
    if len(text) <= n:
        return text
    return f"[... {len(text) - n} chars omitted ...]\n" + text[-n:]


def parse_ctest(output: str) -> tuple[int | None, int | None]:
    m = _CTEST_SUMMARY.search(output)
    if not m:
        return None, None
    failed, total = int(m.group(2)), int(m.group(3))
    return total - failed, total


def count_diagnostics(output: str) -> tuple[int, int]:
    errors = warnings = 0
    for m in _COMPILER_DIAG.finditer(output):
        if m.group(1) == "error":
            errors += 1
        else:
            warnings += 1
    return errors, warnings


def failed_tests(output: str, limit: int = 20) -> list[str]:
    """Names from ctest's 'The following tests FAILED:' block, with the reason."""
    _, found, block = output.partition("The following tests FAILED:")
    return [f"{n} ({why})" for n, why in _FAILED_TEST.findall(block)][:limit] if found else []


def error_lines(output: str, limit: int = 5) -> list[str]:
    return [ln.strip() for ln in output.splitlines()
            if re.match(r"[^\s:][^:]*:\d+:\d+: (?:fatal )?error: ", ln)][:limit]


def sanitizer_lines(output: str, limit: int = 10) -> list[str]:
    out = []
    for line in output.splitlines():
        if _SANITIZER.search(line):
            out.append(line.strip())
            if len(out) >= limit:
                break
    return out


def run_step(step: str, cmd: list[str], cwd: str, timeout: int,
             env: dict[str, str] | None = None) -> StepResult:
    start = time.monotonic()
    proc = subprocess.Popen(
        cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        errors="replace", start_new_session=True, env=env,
    )
    try:
        out, _ = proc.communicate(timeout=timeout)
        timed_out = False
    except subprocess.TimeoutExpired:
        # Kill the whole process group: a deadlocked test must not survive.
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        out, _ = proc.communicate()
        out = (out or "") + f"\n[gym] {step} timed out after {timeout}s (deadlock or infinite loop?)"
        timed_out = True
    return StepResult(step, cmd, proc.returncode, round(time.monotonic() - start, 2),
                      out or "", timed_out)


def require_tools() -> list[str]:
    return [t for t in ("cmake", "ninja", "ctest") if shutil.which(t) is None]


def build_and_test(ws: Workspace, session_id: str, preset: str = "asan",
                   run_tests: bool = True, record: bool = True) -> RunSummary:
    if preset not in PRESETS:
        raise ValueError(f"preset must be one of {PRESETS}")
    missing = require_tools()
    if missing:
        raise RuntimeError(f"missing tools on PATH: {missing}")
    try:
        with session_lock(ws, session_id, "build", blocking=False):
            summary = _run(ws, session_id, preset, run_tests)
    except BlockingIOError as e:
        raise BuildBusy(f"a build of {session_id} is already running; retry when it ends") from e
    if record:
        update_state(ws, session_id, lambda s: s.builds.append(summary.brief()))
    return summary


def _run(ws: Workspace, session_id: str, preset: str, run_tests: bool) -> RunSummary:
    sdir = str(ws.session_dir(session_id))
    # Hash first: if the candidate saves during the build, the run counts as stale.
    summary = RunSummary(session_id, preset, ok=False,
                         solution_sha=solution_digest(ws, session_id))
    plan = [("configure", ["cmake", "--preset", preset]),
            ("build", ["cmake", "--build", "--preset", preset])]
    if run_tests:
        plan.append(("test", ["ctest", "--preset", preset]))
    full_output = []
    for step, cmd in plan:
        r = run_step(step, cmd, sdir, TIMEOUTS[step])
        full_output.append(r.output_tail)
        if step == "build":
            summary.compiler_errors, summary.compiler_warnings = count_diagnostics(r.output_tail)
            summary.first_errors = error_lines(r.output_tail)
        if step == "test":
            summary.tests_passed, summary.tests_total = parse_ctest(r.output_tail)
            summary.failed_tests = failed_tests(r.output_tail)
        r.output_tail = tail(r.output_tail)
        summary.steps.append(r)
        if not r.ok:
            break
    summary.sanitizer_reports = sanitizer_lines("\n".join(full_output))
    summary.ok = all(s.ok for s in summary.steps) and len(summary.steps) == len(plan)
    return summary


def verify_scaffold(ws: Workspace, session_id: str, reference: str, preset: str = "asan") -> dict:
    """Prove that the interviewer's tests compile and pass against a reference solution.

    The reference lives only in a temporary copy outside the workspace that is
    deleted afterwards; it never reaches the session, its state or the call log.
    """
    if not reference.strip():
        raise ValueError("reference_solution must not be empty")
    if not has_real_tests(ws, session_id):
        raise ValueError("tests/ still holds only the placeholder; write the tests first")
    sdir = ws.session_dir(session_id)
    sha = tests_digest(ws, session_id)
    with tempfile.TemporaryDirectory(prefix="gym-verify-") as tmp:
        root = Path(tmp)
        shutil.copytree(ws.root / "cmake", root / "cmake")
        copy = root / "sessions" / session_id
        shutil.copytree(sdir, copy, ignore=shutil.ignore_patterns("build", "solution"))
        (copy / "solution").mkdir()
        (copy / "solution" / "solution.hpp").write_text(reference, encoding="utf-8")
        d = build_and_test(Workspace(root), session_id, preset, record=False).digest()
    check = {"ok": d["ok"], "preset": preset, "tests_total": d["tests_total"], "tests_sha": sha}
    update_state(ws, session_id, lambda s: setattr(s, "scaffold_check", check))
    return d


def run_benchmark(ws: Workspace, session_id: str, filter_regex: str = "") -> StepResult:
    """Build the release preset and run bench/ (Google Benchmark)."""
    s = build_and_test(ws, session_id, "release", run_tests=False, record=False)
    sdir = ws.session_dir(session_id)
    if not s.ok:
        return s.steps[-1]
    exe = sdir / "build" / "release" / "bench"
    if not exe.is_file():
        return StepResult("bench", [str(exe)], None, 0.0,
                          "no bench binary: add bench/*.cpp and install libbenchmark-dev")
    cmd = [str(exe), "--benchmark_repetitions=3", "--benchmark_report_aggregates_only=true"]
    if filter_regex:
        cmd.append(f"--benchmark_filter={filter_regex}")
    r = run_step("bench", cmd, str(sdir), TIMEOUTS["bench"])
    r.output_tail = tail(r.output_tail)
    return r
