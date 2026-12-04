# backend/sandbox/subprocess_runner.py
"""
Lightweight sandbox for hosts without Docker (for example Hugging Face Spaces).
Enable with SANDBOX_MODE=subprocess. Defense in depth, NOT equal to container isolation:
AST whitelist + empty environment + OS resource limits (prlimit) + timeout.
"""
import ast
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from typing import Any

import pandas as pd

logger = logging.getLogger("app")

RUNNER_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "runner.py")
PRLIMIT = shutil.which("prlimit")
MAX_CODE_CHARS = 6000
MAX_DATA_BYTES = 30 * 1024 * 1024


def _int_env(name: str, default: int) -> int:
    try:
        return max(1, int(os.environ.get(name, default)))
    except (TypeError, ValueError):
        return default


_SLOTS = threading.BoundedSemaphore(_int_env("SUBPROCESS_SANDBOX_MAX_CONCURRENT", 2))
_QUEUE_WAIT_SECONDS = _int_env("SANDBOX_QUEUE_WAIT_SECONDS", 15)


class SubprocessSandboxError(Exception):
    """Infrastructure problem (busy, cannot start). Code problems raise ValueError instead."""


def subprocess_sandbox_enabled() -> bool:
    mode = (os.environ.get("SANDBOX_MODE") or "").strip().lower()
    return mode == "subprocess" and os.name == "posix" and bool(PRLIMIT)


_ALLOWED_PD = {
    "DataFrame", "Series", "concat", "merge", "to_datetime", "to_numeric", "to_timedelta", "cut", "qcut",
    "get_dummies", "pivot_table", "crosstab", "isna", "isnull", "notna", "notnull", "NA", "NaT",
    "Timestamp", "Timedelta", "date_range", "unique", "melt", "Categorical", "Index", "MultiIndex",
    "Grouper", "api",
}
_ALLOWED_NP = {
    "nan", "inf", "pi", "e", "mean", "median", "std", "var", "sum", "min", "max", "abs", "sqrt", "log",
    "log2", "log10", "log1p", "exp", "round", "floor", "ceil", "where", "select", "clip", "percentile",
    "quantile", "corrcoef", "cov", "array", "arange", "linspace", "isnan", "isfinite", "isinf",
    "nanmean", "nansum", "nanmedian", "nanstd", "nanmin", "nanmax", "nanpercentile", "nanquantile",
    "cumsum", "cumprod", "diff", "sort", "argsort", "unique", "polyfit", "polyval", "int64", "int32",
    "float64", "float32", "bool_", "number", "maximum", "minimum", "power", "sign", "histogram",
    "digitize", "average", "count_nonzero", "isin", "any", "all", "prod", "ptp", "size", "zeros",
    "ones", "full", "interp", "mod", "add", "subtract", "multiply", "divide", "floor_divide",
    "argmax", "argmin", "ndarray",
}
_SAFE_TO = {"to_dict", "to_list", "to_numpy", "to_frame", "to_period", "to_timestamp", "to_pydatetime", "to_series"}
_BLOCKED_ATTRS = {
    "format", "format_map", "eval", "query", "style", "plot", "hist", "boxplot",
    "tofile", "dump", "dumps", "load", "loads", "save", "savez", "savetxt", "memmap",
    "ctypes", "system", "popen",
}
_BLOCKED_CONST_NAMES = {"eval", "query", "style", "plot", "hist", "boxplot", "dump", "dumps", "tofile"}
_BLOCKED_NAMES = {
    "open", "eval", "exec", "compile", "getattr", "setattr", "delattr", "globals", "locals", "vars",
    "dir", "input", "breakpoint", "type", "object", "memoryview", "help", "exit", "quit",
    "classmethod", "staticmethod", "super", "property",
}
_FORBIDDEN_NODES = (
    ast.Import, ast.ImportFrom, ast.Global, ast.Nonlocal, ast.ClassDef,
    ast.AsyncFunctionDef, ast.Await, ast.AsyncFor, ast.AsyncWith,
)
_IMPORT_LINES = re.compile(r"(?m)^\s*import\s+(?:pandas\s+as\s+pd|numpy\s+as\s+np)\s*$")


def validate_code_ast(code: str) -> None:
    """Raises ValueError (with a user-readable reason) unless the code only uses allowed constructs."""
    if not isinstance(code, str) or not code.strip():
        raise ValueError("The generated code is empty.")
    if len(code) > MAX_CODE_CHARS:
        raise ValueError("The generated code is too long.")
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        raise ValueError(f"The generated code has a syntax error: {e.msg}")

    attribute_value_ids = {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Attribute)}

    for node in ast.walk(tree):
        if isinstance(node, _FORBIDDEN_NODES):
            raise ValueError("The generated code uses a construct that is not allowed (imports, classes or async code).")

        if isinstance(node, ast.Name):
            if node.id.startswith("_") or node.id in _BLOCKED_NAMES:
                raise ValueError(f"The generated code uses a name that is not allowed: '{node.id}'.")
            if node.id in ("pd", "np") and id(node) not in attribute_value_ids:
                raise ValueError("pd and np may only be used as pd.<function> or np.<function>.")

        elif isinstance(node, ast.Attribute):
            attr = node.attr
            if attr.startswith("_"):
                raise ValueError("Private attributes are not allowed.")
            base = node.value.id if isinstance(node.value, ast.Name) else None
            if base == "pd":
                if attr not in _ALLOWED_PD:
                    raise ValueError(f"pd.{attr} is not allowed in sandboxed analysis.")
            elif base == "np":
                if attr not in _ALLOWED_NP:
                    raise ValueError(f"np.{attr} is not allowed in sandboxed analysis.")
            else:
                if (
                    attr in _BLOCKED_ATTRS
                    or attr.startswith("read_")
                    or (attr.startswith("to_") and attr not in _SAFE_TO)
                ):
                    raise ValueError(f"The method '.{attr}' is not allowed in sandboxed analysis.")

        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            value = node.value
            if value.isidentifier() and (
                value.startswith("_")
                or value.startswith("read_")
                or (value.startswith("to_") and value not in _SAFE_TO)
                or value in _BLOCKED_CONST_NAMES
            ):
                raise ValueError("The generated code refers to a method name that is not allowed.")


def run_code_in_subprocess(code: str, df: pd.DataFrame, timeout_seconds: int = 30) -> Any:
    code = _IMPORT_LINES.sub("", code or "")
    validate_code_ast(code)

    csv_text = df.to_csv(index=False)
    if len(csv_text) > MAX_DATA_BYTES:
        raise ValueError("This dataset is too large for Python analysis on this server. Use SQL queries instead.")
    payload = json.dumps({"code": code, "csv": csv_text})

    if not _SLOTS.acquire(timeout=_QUEUE_WAIT_SECONDS):
        raise SubprocessSandboxError("The analysis sandbox is busy. Please try again in a moment.")

    workdir = tempfile.mkdtemp(prefix="sbx_")
    try:
        memory_bytes = _int_env("SANDBOX_MEMORY_MB", 1536) * 1024 * 1024
        cpu_seconds = _int_env("SANDBOX_CPU_SECONDS", 20)
        cmd = [
            PRLIMIT,
            f"--as={memory_bytes}",
            f"--cpu={cpu_seconds}",
            "--fsize=1000000",
            "--nofile=128",
            sys.executable, "-I", RUNNER_PATH,
        ]
        env = {  # no secrets, no inherited variables
            "PATH": "/usr/local/bin:/usr/bin:/bin",
            "HOME": workdir,
            "OMP_NUM_THREADS": "1",
            "OPENBLAS_NUM_THREADS": "1",
            "MKL_NUM_THREADS": "1",
            "NUMEXPR_NUM_THREADS": "1",
        }
        try:
            proc = subprocess.run(
                cmd, input=payload, capture_output=True, text=True,
                timeout=timeout_seconds, cwd=workdir, env=env,
            )
        except subprocess.TimeoutExpired:
            raise ValueError(f"The analysis took longer than {timeout_seconds} seconds and was stopped.")
        except OSError as e:
            raise SubprocessSandboxError(f"The analysis sandbox could not start: {e}")
    finally:
        _SLOTS.release()
        shutil.rmtree(workdir, ignore_errors=True)

    if proc.returncode != 0:
        logger.warning("Subprocess sandbox exited with code %s: %s", proc.returncode, (proc.stderr or "")[-300:])
        raise ValueError("The analysis ran out of memory or time, or crashed. Try a simpler question.")

    lines = (proc.stdout or "").strip().splitlines()
    if not lines:
        raise ValueError("The analysis did not produce any output.")
    try:
        output = json.loads(lines[-1])
    except json.JSONDecodeError:
        raise ValueError("The analysis returned an unreadable result.")

    if not output.get("success"):
        raise ValueError(str(output.get("error") or "The analysis failed.")[:300])
    return output["result"]