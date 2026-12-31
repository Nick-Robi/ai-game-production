import ctypes
import errno
import importlib.util
import io
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

SOURCE = Path(__file__).resolve().parents[1] / ".agents/skills/webapp-testing/scripts/with_server.py"
spec = importlib.util.spec_from_file_location("studio_servers", SOURCE)
assert spec and spec.loader
server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(server)


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.output = self.enterContext(redirect_stdout(io.StringIO()))
        self.clock = 0.0
        self.children = []
        self.occupied = set()
        self.lingering = set()
        self.queries = []
        self.platform = MagicMock()
        self.platform.waitid.return_value = None
        self.platform.killpg.side_effect = self.signal_group
        self.enterContext(patch.object(server, "os", self.platform, create=True))
        self.enterContext(patch.object(server, "signal", SimpleNamespace(SIGTERM=15, SIGKILL=9), create=True))
        self.enterContext(patch.object(server, "IS_WINDOWS", False, create=True))
        self.enterContext(
            patch.object(
                server,
                "time",
                SimpleNamespace(monotonic=lambda: self.clock, time=lambda: self.clock, sleep=self.advance),
            )
        )
        self.connect = self.enterContext(patch.object(server.socket, "create_connection", side_effect=self.probe))
        self.socket = self.enterContext(patch.object(server.socket, "socket"))
        self.socket.return_value.__enter__.return_value.bind.side_effect = self.bind
        self.launch = self.enterContext(patch.object(server.subprocess, "Popen", side_effect=self.start))
        self.command = self.enterContext(patch.object(server.subprocess, "run"))
        self.command.return_value.returncode = 17
        self.kernel = self.enterContext(patch.object(ctypes, "WinDLL", create=True)).return_value
        self.kernel.CreateJobObjectW.return_value = 2**33 + 7
        self.kernel.QueryInformationJobObject.side_effect = self.query_job

    def advance(self, seconds):
        self.clock += seconds

    def bind(self, address):
        if address[1] in self.occupied:
            raise OSError(errno.EADDRINUSE, "busy")

    def probe(self, address, timeout):
        if self.command.called and address[1] not in self.lingering:
            raise ConnectionRefusedError
        self.queries.append(address[1])
        return MagicMock()

    def signal_group(self, pid, sig):
        if sig == 0:
            raise ProcessLookupError

    def start(self, *args, **kwargs):
        process = MagicMock(pid=7000 + len(self.children))
        process._handle = process.pid
        process.poll.return_value = None
        self.children.append(process)
        return process

    def query_job(self, job, kind, buffer, size, used):
        buffer._obj.active = 0
        return True

    def invoke(self, *ports):
        argv = ["with_server.py", "--timeout", "2"]
        for port in ports:
            argv.extend(["--server", f"cd web && serve {port}", "--port", str(port)])
        argv.extend(["--", "run-tests", "--headless"])
        with patch.object(sys, "argv", argv), self.assertRaises(SystemExit) as result:
            server.main()
        return result.exception.code

    def test_occupied_second_port_blocks_all_launches(self):
        self.occupied.add(5173)
        with self.assertRaisesRegex(RuntimeError, "5173"):
            self.invoke(3000, 5173)
        self.launch.assert_not_called()
        self.command.assert_not_called()
        self.platform.killpg.assert_not_called()

    def test_rejects_repeated_port(self):
        with self.assertRaisesRegex(RuntimeError, "3000"):
            self.invoke(3000, 3000)
        self.launch.assert_not_called()

    def test_occupied_during_first_launch_stops_owned_group_only(self):
        def moved(address, timeout):
            self.occupied.add(5173)
            return self.probe(address, timeout)

        self.connect.side_effect = moved
        with self.assertRaisesRegex(RuntimeError, "5173"):
            self.invoke(3000, 5173)
        self.launch.assert_called_once()
        self.command.assert_not_called()
        self.assertEqual({c.args[0] for c in self.platform.killpg.call_args_list}, {7000})

    def test_lost_first_listener_stops_automation(self):
        def disconnected(address, timeout):
            if address[1] == 3000 and 5173 in self.queries:
                raise ConnectionRefusedError
            return self.probe(address, timeout)

        self.connect.side_effect = disconnected
        with self.assertRaisesRegex(RuntimeError, "3000"):
            self.invoke(3000, 5173)
        self.command.assert_not_called()

    def test_inherits_both_output_streams(self):
        self.assertEqual(self.invoke(3000), 17)
        kwargs = self.launch.call_args.kwargs
        self.assertIsNone(kwargs.get("stdout"))
        self.assertIsNone(kwargs.get("stderr"))
        self.assertTrue(kwargs["shell"])
        self.command.assert_called_once_with(["run-tests", "--headless"])

    def test_all_process_groups_stopped_before_success(self):
        self.assertEqual(self.invoke(3000, 5173), 17)
        for launch, child in zip(self.launch.call_args_list, self.children, strict=True):
            self.assertTrue(launch.kwargs.get("start_new_session"))
            self.platform.killpg.assert_any_call(child.pid, 15)
            self.platform.killpg.assert_any_call(child.pid, 0)
            child.wait.assert_called()
        self.assertEqual({c.args[0] for c in self.platform.killpg.call_args_list}, {7000, 7001})
        self.assertIn("All servers stopped", self.output.getvalue())

    def test_first_child_exits_while_second_is_starting(self):
        def status(kind, pid, flags):
            return object() if pid == 7000 and 5173 in self.queries else None

        self.platform.waitid.side_effect = status
        with self.assertRaisesRegex(RuntimeError, "exited"):
            self.invoke(3000, 5173)
        self.command.assert_not_called()
        self.assertEqual(len(self.children), 2)
        for child in self.children:
            child.wait.assert_called()

    def test_early_exit_cannot_be_hidden_by_listener(self):
        self.platform.waitid.return_value = object()
        with self.assertRaisesRegex(RuntimeError, "exited"):
            self.invoke(3000)
        self.command.assert_not_called()
        self.platform.killpg.assert_any_call(7000, 15)

    def test_timeout_is_bounded_and_still_cleans_up(self):
        self.connect.side_effect = ConnectionRefusedError
        with self.assertRaisesRegex(RuntimeError, "3000"):
            self.invoke(3000)
        self.assertLessEqual(self.clock, 7.1)
        self.command.assert_not_called()
        self.children[0].wait.assert_called()

    def test_automation_error_still_stops_each_owned_group(self):
        self.command.side_effect = OSError("automation failed")
        with self.assertRaisesRegex(OSError, "automation failed"):
            self.invoke(3000, 5173)
        for pid in [7000, 7001]:
            self.platform.killpg.assert_any_call(pid, 15)
            self.platform.killpg.assert_any_call(pid, 0)

    def test_listener_available_only_on_ipv6(self):
        def accept_ipv6(address, timeout):
            if address[0] != "::1":
                raise ConnectionRefusedError
            return self.probe(address, timeout)

        self.connect.side_effect = accept_ipv6
        with patch.object(server, "LOOPBACK", [(2, "127.0.0.1"), (23, "::1")]):
            self.assertEqual(self.invoke(3000), 17)

    def test_waitid_required_before_creating_a_group(self):
        del self.platform.waitid
        with self.assertRaisesRegex(RuntimeError, "waitid"):
            self.invoke(3000)
        self.launch.assert_not_called()

    def test_group_still_alive_is_not_announced_as_stopped(self):
        def signal(pid, sig):
            if pid == 7000:
                self.signal_group(pid, sig)

        self.platform.killpg.side_effect = signal
        with self.assertRaisesRegex(RuntimeError, "shutdown"):
            self.invoke(3000, 5173)
        self.platform.killpg.assert_any_call(7001, 9)
        self.platform.killpg.assert_any_call(7000, 15)
        self.assertNotIn("All servers stopped", self.output.getvalue())

    def test_windows_assigns_before_launch_and_verifies_job(self):
        server.IS_WINDOWS = True
        events = MagicMock()
        events.attach_mock(self.kernel, "kernel")
        child = self.start()
        events.attach_mock(child.stdin, "gate")
        self.launch.side_effect = None
        self.launch.return_value = child
        self.assertEqual(self.invoke(3000), 17)
        self.kernel.AssignProcessToJobObject.assert_called_once()
        self.kernel.TerminateJobObject.assert_called_once()
        self.kernel.QueryInformationJobObject.assert_called_once()
        self.kernel.CloseHandle.assert_called_once()
        settings = self.kernel.SetInformationJobObject.call_args.args
        self.assertEqual(settings[1], 9)
        self.assertEqual(settings[2]._obj.flags, 0x2000)
        self.assertEqual(settings[3], 144 if ctypes.sizeof(ctypes.c_void_p) == 8 else 112)
        self.assertEqual(self.kernel.QueryInformationJobObject.call_args.args[3], 48)
        child.stdin.write.assert_called_once_with(b"1")
        names = [c[0] for c in events.mock_calls]
        self.assertLess(names.index("kernel.AssignProcessToJobObject"), names.index("gate.write"))
        self.assertLess(names.index("kernel.TerminateJobObject"), names.index("kernel.QueryInformationJobObject"))
        self.assertIn("cd web && serve 3000", self.launch.call_args.args[0])
        self.assertIsNone(self.launch.call_args.kwargs.get("stderr"))
        self.assertIsNone(self.launch.call_args.kwargs.get("stdout"))
        self.command.assert_called_once_with(["run-tests", "--headless"])
        self.platform.killpg.assert_not_called()

    def test_surviving_listener_does_not_trigger_process_sweep(self):
        self.lingering.add(3000)
        with self.assertRaisesRegex(RuntimeError, "shutdown on port 3000"):
            self.invoke(3000)
        self.assertEqual({c.args[0] for c in self.platform.killpg.call_args_list}, {7000})
        self.assertNotIn("All servers stopped", self.output.getvalue())
        self.command.assert_called_once_with(["run-tests", "--headless"])

    def test_windows_assignment_failure_never_releases_command(self):
        server.IS_WINDOWS = True
        self.kernel.AssignProcessToJobObject.return_value = 0
        with self.assertRaises(OSError):
            self.invoke(3000)
        self.children[0].stdin.write.assert_not_called()
        self.children[0].wait.assert_called()
        self.kernel.CloseHandle.assert_called_once()
        self.command.assert_not_called()

    def test_windows_gate_requires_release_byte(self):
        shell = self.enterContext(patch.object(server.subprocess, "call", return_value=23))
        command = "cd web && serve 3000"
        self.enterContext(patch.object(sys, "argv", ["-c", command]))
        for data, expected in [(b"", 1), (b"1", 23)]:
            stream = SimpleNamespace(buffer=io.BytesIO(data))
            with patch.object(sys, "stdin", stream), self.assertRaises(SystemExit) as result:
                exec(server._WINDOWS_LAUNCH, {})
            self.assertEqual(result.exception.code, expected)
            if not data:
                shell.assert_not_called()
        shell.assert_called_once_with(command, shell=True, stdin=server.subprocess.DEVNULL)

    def test_windows_launcher_exits_during_probe(self):
        server.IS_WINDOWS = True
        child = self.start()
        child.poll.side_effect = [None, 0]
        self.launch.side_effect = None
        self.launch.return_value = child
        with self.assertRaisesRegex(RuntimeError, "exited"):
            self.invoke(3000)
        self.command.assert_not_called()
        self.kernel.TerminateJobObject.assert_called_once()
        child.wait.assert_called_once()

    def test_windows_descendant_outlives_shell(self):
        server.IS_WINDOWS = True

        def busy(job, kind, buffer, size, used):
            buffer._obj.active = 1
            return True

        self.kernel.QueryInformationJobObject.side_effect = busy
        with self.assertRaisesRegex(RuntimeError, "shutdown"):
            self.invoke(3000)
        self.kernel.TerminateJobObject.assert_called_once()
        self.kernel.CloseHandle.assert_called_once()
        self.assertNotIn("All servers stopped", self.output.getvalue())


if __name__ == "__main__":
    unittest.main()
