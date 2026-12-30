"""Language-neutral development probes. One UTF-8 JSON value per line, no runtime dependencies."""

import json
import os
import subprocess
import sys
from statistics import median
from tempfile import TemporaryFile
from time import perf_counter


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key: {key}")
        result[key] = value
    return result


def load(text):
    value = json.loads(text, object_pairs_hook=unique)
    encode(value)  # Reject non-finite numbers and invalid Unicode, also in configuration.
    return value


def encode(value):
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).encode()


def execute(root, argv, timeout, data=b"", *, capture=False, verbose=False):
    command = [sys.executable if part == "{python}" else part for part in argv]
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
    with TemporaryFile() as output, TemporaryFile() as errors:
        start = perf_counter()
        try:
            result = subprocess.run(
                command,
                cwd=root,
                env=env,
                input=data,
                stdout=output,
                stderr=errors if capture else subprocess.STDOUT,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as error:
            raise ValueError(f"{command[0]} timed out after {timeout}s") from error
        elapsed = perf_counter() - start
        if result.returncode or verbose:
            log = errors if capture else output
            log.seek(0 if verbose else max(0, log.tell() - 1500))
            print(log.read().decode("utf8", "replace").rstrip(), file=sys.stderr)
        if result.returncode:
            raise ValueError(f"{command[0]} exited {result.returncode}")
        if not capture:
            return elapsed, b""
        output.seek(0)
        content = output.read(8 * 1024 * 1024 + 1)
        if len(content) > 8 * 1024 * 1024:
            raise ValueError("adapter output exceeds 8 MiB")
        return elapsed, content


def check_rows(output, cases):
    rows = output.splitlines()
    if len(rows) != len(cases):
        raise ValueError(f"adapter returned {len(rows)} rows for {len(cases)} cases")
    for index, (row, case) in enumerate(zip(rows, cases, strict=True), 1):
        try:
            actual = encode(load(row.decode("utf8")))
        except ValueError as error:
            raise ValueError(f"invalid JSON on adapter row {index}: {error}") from error
        if actual != encode(case["expect"]):
            raise ValueError(f"adapter mismatch on row {index} ({case['name']})")


def measure(root, config, stage, verbose):
    cases = config["cases"]
    if stage in ("unittest", "negative"):
        cases = [case for case in cases if case.get("negative", False) == (stage == "negative")]
    data = b"".join(encode(case["input"]) + b"\n" for case in cases)
    times = []
    repeats = {"bench": 5, "compat_check": 2}.get(stage, 1)
    for _ in range(repeats):
        elapsed, output = execute(
            root, config["adapter"], config["timeout"], data, capture=True, verbose=verbose
        )
        check_rows(output, cases)
        times.append(elapsed)
    detail = f"{len(cases)} cases x {repeats}"
    if stage == "compat_check" and "reference" in config:
        _, previous = execute(
            root, config["reference"], config["timeout"], data, capture=True, verbose=verbose
        )
        check_rows(previous, cases)
        detail += " + reference"
    if stage == "bench":
        detail += f" median={median(times) * 1000:.2f}ms including process startup"
    return detail
