#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# WHY(compat): Studio modified `is_server_ready` and process ownership from anthropics/skills@e4bb5d960d87. See NOTICE.md.

import argparse
import ctypes
import errno
import os
import signal
import socket
import subprocess
import sys
import time
from contextlib import ExitStack, contextmanager, suppress

IS_WINDOWS = os.name == "nt"
LOOPBACK = [(socket.AF_INET, "127.0.0.1")]
if socket.has_ipv6:
    LOOPBACK.append((socket.AF_INET6, "::1"))


def _check_port(port):
    if not 1 <= port <= 65535:
        raise RuntimeError(f"Invalid server port {port}")
    for family, host in LOOPBACK:
        try:
            with socket.socket(family, socket.SOCK_STREAM) as probe:
                if IS_WINDOWS and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                    probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                probe.bind((host, port))
        except OSError as error:
            if family == socket.AF_INET6 and error.errno in (
                errno.EAFNOSUPPORT,
                errno.EADDRNOTAVAIL,
                errno.EPROTONOSUPPORT,
            ):
                continue
            raise RuntimeError(f"Server port {port} unavailable on {host}: {error}") from error


def _accepting(port, deadline):
    for index, (_, host) in enumerate(LOOPBACK):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        try:
            timeout = min(1, remaining / (len(LOOPBACK) - index))
            with socket.create_connection((host, port), timeout=timeout):
                return True
        except OSError:
            continue
    return False


def _exited(process):
    if IS_WINDOWS:
        return process.poll() is not None
    # WHY(platform): POSIX WNOWAIT reserves the leader PID until the last signal to its process group.
    return os.waitid(os.P_PID, process.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT) is not None


def _require_live(processes):
    for process in processes:
        if _exited(process):
            raise RuntimeError(f"Server process {process.pid} exited before automation")


def is_server_ready(port, timeout=30, processes=()):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        _require_live(processes)
        if _accepting(port, deadline):
            _require_live(processes)
            return True
        time.sleep(max(0, min(0.5, deadline - time.monotonic())))
    return False


def _wait_until(done):
    deadline = time.monotonic() + 5
    while not done():
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.05)
    return True


def _group_gone(pid):
    try:
        os.killpg(pid, 0)
    except ProcessLookupError:
        return True
    return False


@contextmanager
def _posix_server(command):
    if not hasattr(os, "waitid") or not hasattr(os, "WNOWAIT"):
        raise RuntimeError("Safe server group shutdown requires POSIX waitid with WNOWAIT")
    process = subprocess.Popen(command, shell=True, start_new_session=True)
    try:
        yield process
    finally:
        with suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGTERM)
            _wait_until(lambda: _exited(process))
            os.killpg(process.pid, signal.SIGKILL)
        process.wait(timeout=5)
        if not _wait_until(lambda: _group_gone(process.pid)):
            raise RuntimeError(f"Could not verify shutdown of process group {process.pid}")


_JOB_BASIC_ACCOUNTING = 1
_JOB_EXTENDED_LIMITS = 9
_JOB_KILL_ON_CLOSE = 0x2000


class _JobLimits(ctypes.Structure):
    _fields_ = [
        ("time_limits", ctypes.c_int64 * 2),
        ("flags", ctypes.c_uint32),
        ("working_set", ctypes.c_size_t * 2),
        ("process_limit", ctypes.c_uint32),
        ("affinity", ctypes.c_size_t),
        ("priority", ctypes.c_uint32),
        ("scheduling", ctypes.c_uint32),
        ("io", ctypes.c_uint64 * 6),
        ("memory", ctypes.c_size_t * 4),
    ]


class _JobAccounting(ctypes.Structure):
    _fields_ = [
        ("times", ctypes.c_int64 * 4),
        ("faults", ctypes.c_uint32),
        ("total", ctypes.c_uint32),
        ("active", ctypes.c_uint32),
        ("terminated", ctypes.c_uint32),
    ]


def _check_windows(result, operation):
    if not result:
        raise OSError(f"Windows server job failed to {operation}")


# WHY(platform): Windows must assign the waiting interpreter to its job before the shell can spawn descendants.
_WINDOWS_LAUNCH = (
    "import subprocess,sys\n"
    "if sys.stdin.buffer.read(1) != b'1': sys.exit(1)\n"
    "sys.exit(subprocess.call(sys.argv[1], shell=True, stdin=subprocess.DEVNULL))"
)


@contextmanager
def _windows_server(command):
    kernel = ctypes.WinDLL("kernel32")
    kernel.CreateJobObjectW.restype = ctypes.c_void_p
    job = ctypes.c_void_p(kernel.CreateJobObjectW(None, None))
    _check_windows(job, "create job")

    def empty():
        info = _JobAccounting()
        result = kernel.QueryInformationJobObject(
            job, _JOB_BASIC_ACCOUNTING, ctypes.byref(info), ctypes.sizeof(info), None
        )
        _check_windows(result, "query job")
        return info.active == 0

    try:
        limits = _JobLimits(flags=_JOB_KILL_ON_CLOSE)
        result = kernel.SetInformationJobObject(job, _JOB_EXTENDED_LIMITS, ctypes.byref(limits), ctypes.sizeof(limits))
        _check_windows(result, "set kill on close")
        process = subprocess.Popen([sys.executable, "-ISB", "-c", _WINDOWS_LAUNCH, command], stdin=subprocess.PIPE)
        try:
            with process.stdin:
                handle = ctypes.c_void_p(int(process._handle))
                _check_windows(kernel.AssignProcessToJobObject(job, handle), "assign launcher")
                process.stdin.write(b"1")
            yield process
        finally:
            _check_windows(kernel.TerminateJobObject(job, 1), "stop job")
            process.wait(timeout=5)
            if not _wait_until(empty):
                raise RuntimeError(f"Could not verify shutdown of server job {process.pid}")
    finally:
        _check_windows(kernel.CloseHandle(job), "close job")


def main():
    parser = argparse.ArgumentParser(description="Run command with one or more servers")
    parser.add_argument(
        "--server", action="append", dest="servers", required=True, help="Server command (can be repeated)"
    )
    parser.add_argument(
        "--port",
        action="append",
        dest="ports",
        type=int,
        required=True,
        help="Port for each server (must match --server count)",
    )
    parser.add_argument("--timeout", type=int, default=30, help="Timeout in seconds per server (default: 30)")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="Command to run after server(s) ready")
    args = parser.parse_args()
    if args.command and args.command[0] == "--":
        args.command = args.command[1:]
    if not args.command:
        print("Error: No command specified to run")
        sys.exit(1)
    if len(args.servers) != len(args.ports):
        print("Error: Number of --server and --port arguments must match")
        sys.exit(1)

    ports = set()
    for port in args.ports:
        if port in ports:
            raise RuntimeError(f"Duplicate server port {port}")
        _check_port(port)
        ports.add(port)

    launch = _windows_server if IS_WINDOWS else _posix_server
    with ExitStack() as stack:
        processes = []
        for i, (cmd, port) in enumerate(zip(args.servers, args.ports, strict=True)):
            if len(args.ports) > 1:
                _require_live(processes)
                _check_port(port)
            print(f"Starting server {i + 1}/{len(args.servers)}: {cmd}")
            processes.append(stack.enter_context(launch(cmd)))
            print(f"Waiting for server on port {port}...")
            if not is_server_ready(port, args.timeout, processes):
                raise RuntimeError(f"Server failed to start on port {port} within {args.timeout}s")
            print(f"Server ready on port {port}")

        for port in args.ports[:-1]:
            if not _accepting(port, time.monotonic() + 1):
                raise RuntimeError(f"Server no longer listening on port {port}")
        _require_live(processes)
        print(f"\nAll {len(processes)} server(s) ready")
        print(f"Running: {' '.join(args.command)}\n")
        result = subprocess.run(args.command)
        print(f"\nStopping {len(processes)} server(s)...")

    for port in args.ports:
        if _accepting(port, time.monotonic() + 1):
            raise RuntimeError(f"Could not verify shutdown on port {port}")
    print("All servers stopped")
    sys.exit(result.returncode)


if __name__ == "__main__":
    main()
