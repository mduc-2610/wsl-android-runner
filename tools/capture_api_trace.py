#!/usr/bin/env python3
"""Collect structured ApiTrace messages from one running Android app process."""

import argparse
import shutil
import subprocess
import sys
from pathlib import Path


class CaptureError(RuntimeError):
    """Raised when ADB or the selected app process is unavailable."""


def parse_args():
    parser = argparse.ArgumentParser(
        description="Stream ApiTrace-tagged debug logs from a running Android app."
    )
    parser.add_argument("--package", required=True, help="Package name of the instrumented app.")
    parser.add_argument(
        "--serial",
        default="127.0.0.1:5555",
        help="ADB device serial (default: 127.0.0.1:5555).",
    )
    parser.add_argument("--adb", default="adb", help="ADB executable (default: adb on PATH).")
    parser.add_argument(
        "--output",
        type=Path,
        help="Append log records to this file; stdout is used when omitted.",
    )
    return parser.parse_args()


def find_pid(adb, serial, package):
    try:
        result = subprocess.run(
            [adb, "-s", serial, "shell", "pidof", "-s", package],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as error:
        raise CaptureError(f"Could not run ADB: {error}") from error

    pid = result.stdout.strip().split()
    if result.returncode or not pid or not pid[0].isdigit():
        detail = result.stderr.strip()
        suffix = f" {detail}" if detail else ""
        raise CaptureError(
            f"No running process found for {package} on {serial}.{suffix} "
            "Launch the instrumented debug app, then retry."
        )
    return pid[0]


def capture(adb, serial, pid, output):
    command = [
        adb,
        "-s",
        serial,
        "logcat",
        f"--pid={pid}",
        "-v",
        "raw",
        "-s",
        "ApiTrace:I",
        "*:S",
    ]
    try:
        destination = output.open("a", encoding="utf-8", buffering=1) if output else sys.stdout
    except OSError as error:
        raise CaptureError(f"Could not open output file {output}: {error}") from error

    close_destination = output is not None
    process = None
    try:
        print(f"Capturing ApiTrace logs from PID {pid}; press Ctrl+C to stop.", file=sys.stderr)
        process = subprocess.Popen(
            command,
            stdout=destination,
            stderr=sys.stderr,
            text=True,
            errors="replace",
            bufsize=1,
        )
        return_code = process.wait()
        if return_code:
            raise CaptureError(f"ADB logcat exited with status {return_code}.")
    except OSError as error:
        raise CaptureError(f"Could not start ADB logcat: {error}") from error
    except KeyboardInterrupt:
        print("Capture stopped.", file=sys.stderr)
    finally:
        if process is not None and process.poll() is None:
            process.terminate()
            process.wait()
        if close_destination:
            destination.close()


def main():
    args = parse_args()
    adb = shutil.which(args.adb)
    if adb is None:
        raise CaptureError(f"ADB executable not found: {args.adb}")

    pid = find_pid(adb, args.serial, args.package)
    capture(adb, args.serial, pid, args.output)


if __name__ == "__main__":
    try:
        main()
    except CaptureError as error:
        print(f"Error: {error}", file=sys.stderr)
        sys.exit(1)
