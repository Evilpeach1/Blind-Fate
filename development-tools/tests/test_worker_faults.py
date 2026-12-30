"""Exercise worker cleanup with real processes and controlled lifecycle failures."""

from multiprocessing import active_children, get_context
from pathlib import Path
from threading import Event, Thread
from time import perf_counter_ns
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from blind_fate import ClosedError
from blind_fate.runtime import DeadlineError, Limits, Plugin, Runtime, WorkerLostError
from blind_fate.runtime import engine as engine_module
from blind_fate.runtime import worker as worker_module
from blind_fate.runtime.codec import Codec
from blind_fate.runtime.deadline import ExecutionDeadline
from blind_fate.runtime.worker import Worker

from .support import CONFIG, Counter, new, read, sample


class BlockingDecoder:
    def __init__(self, entered, release):
        self.entered = entered
        self.release = release

    def __call__(self, item):
        self.entered.set()
        if not self.release.wait(60):
            raise RuntimeError("test decoder was not released")
        return read(item)


class ReclamationTests(TestCase):
    """Use synchronous resource doubles to isolate ownership and retry behavior."""

    def make_runtime(self):
        reference = new()
        try:
            head = Codec(()).encode(reference.snapshot())
        finally:
            reference.close()
        worker = Mock(spec=Worker, pid=123)
        worker.boot.return_value = head
        store = Mock(spec=("checkpoint", "rows", "commit", "close"))
        store.checkpoint.return_value = (0, None)
        store.rows.side_effect = lambda after, through: iter(())
        with patch.object(engine_module, "Worker", return_value=worker):
            runtime = Runtime(
                Plugin(CONFIG, read, Counter()),
                Path("unused-reclamation.db"),
                store_factory=lambda path, identity: store,
            )
        self.addCleanup(runtime.close)
        return runtime, worker, store

    def test_runtime_close_failure_retains_worker_until_explicit_retry(self):
        runtime, worker, store = self.make_runtime()
        before = runtime.snapshot()
        failure = OSError("injected worker close failure")
        with patch.object(worker, "close", side_effect=failure) as failed_close:
            with self.assertRaises(OSError) as caught:
                runtime.close()
            self.assertIs(caught.exception, failure)
            failed_close.assert_called_once_with()
            self.assertIs(runtime._worker, worker)
            self.assertTrue(runtime.stats().closed)
            self.assertTrue(runtime._store_closed)
            store.close.assert_called_once_with()
            with self.assertRaises(ClosedError):
                runtime.accept(sample(1))
            self.assertEqual(runtime.snapshot(), before)
            worker.evaluate.assert_not_called()
            store.commit.assert_not_called()

        runtime.close()
        self.assertIsNone(runtime._worker)
        worker.close.assert_called_once_with()
        runtime.close()
        worker.close.assert_called_once_with()
        store.close.assert_called_once_with()

    def test_store_close_failure_retries_without_closing_released_worker(self):
        runtime, worker, store = self.make_runtime()
        before = runtime.snapshot()
        failure = OSError("injected store close failure")
        with patch.object(store, "close", side_effect=failure) as failed_close:
            with self.assertRaises(OSError) as caught:
                runtime.close()
            self.assertIs(caught.exception, failure)
            failed_close.assert_called_once_with()
            worker.close.assert_called_once_with()
            self.assertIsNone(runtime._worker)
            self.assertIs(runtime._store, store)
            self.assertFalse(runtime._store_closed)
            self.assertTrue(runtime.stats().closed)
            with self.assertRaises(ClosedError):
                runtime.accept(sample(1))
            self.assertEqual(runtime.snapshot(), before)
            worker.evaluate.assert_not_called()
            store.commit.assert_not_called()

        runtime.close()
        self.assertTrue(runtime._store_closed)
        self.assertIsNone(runtime._worker)
        worker.close.assert_called_once_with()
        store.close.assert_called_once_with()
        runtime.close()
        worker.close.assert_called_once_with()
        store.close.assert_called_once_with()
        self.assertTrue(runtime.stats().closed)
        self.assertEqual(runtime.snapshot(), before)
        worker.evaluate.assert_not_called()
        store.commit.assert_not_called()

    def test_both_close_failures_preserve_exception_context_and_resource_ownership(self):
        runtime, worker, store = self.make_runtime()
        before = runtime.snapshot()
        worker_failure = OSError("injected worker close failure")
        store_failure = OSError("injected store close failure")
        with (
            patch.object(worker, "close", side_effect=worker_failure) as failed_worker_close,
            patch.object(store, "close", side_effect=store_failure) as failed_store_close,
        ):
            with self.assertRaises(OSError) as caught:
                runtime.close()
            self.assertIs(caught.exception, store_failure)
            self.assertIs(caught.exception.__context__, worker_failure)
            failed_worker_close.assert_called_once_with()
            failed_store_close.assert_called_once_with()
            self.assertIs(runtime._worker, worker)
            self.assertIs(runtime._store, store)
            self.assertFalse(runtime._store_closed)
            self.assertTrue(runtime.stats().closed)
            with self.assertRaises(ClosedError):
                runtime.accept(sample(1))
            self.assertEqual(runtime.snapshot(), before)
            worker.evaluate.assert_not_called()
            store.commit.assert_not_called()

        # Restoring the resource doubles lets the explicit retry succeed once per resource.
        runtime.close()
        self.assertIsNone(runtime._worker)
        self.assertTrue(runtime._store_closed)
        worker.close.assert_called_once_with()
        store.close.assert_called_once_with()
        runtime.close()
        worker.close.assert_called_once_with()
        store.close.assert_called_once_with()
        self.assertTrue(runtime.stats().closed)
        self.assertEqual(runtime.snapshot(), before)
        worker.evaluate.assert_not_called()
        store.commit.assert_not_called()

    def test_replacement_cleanup_failure_retains_worker_without_spawning(self):
        runtime, worker, store = self.make_runtime()
        before = runtime.snapshot()
        failure = OSError("injected persistent worker close failure")
        with (
            patch.object(engine_module, "Worker") as replacement,
            patch.object(worker, "evaluate", side_effect=WorkerLostError("worker_failed")),
        ):
            with patch.object(worker, "close", side_effect=failure) as failed_close:
                with self.assertRaises(OSError) as caught:
                    runtime.accept(sample(1))
                self.assertIs(caught.exception, failure)
                # The failure path may make one additional, finite cleanup attempt.
                self.assertIn(failed_close.call_count, (1, 2))
                replacement.assert_not_called()
                self.assertIs(runtime._worker, worker)
                self.assertTrue(runtime.stats().closed)
                self.assertEqual(runtime.stats().worker_replacements, 0)
                self.assertEqual(runtime.snapshot(), before)
                store.commit.assert_not_called()
                store.close.assert_called_once_with()
                with self.assertRaises(ClosedError):
                    runtime.accept(sample(1))

            runtime.close()
            self.assertIsNone(runtime._worker)
            worker.close.assert_called_once_with()
            runtime.close()
            worker.close.assert_called_once_with()
            store.close.assert_called_once_with()
            replacement.assert_not_called()

    def make_worker(self):
        process = Mock(spec=("start", "join", "is_alive", "kill", "close", "pid"), pid=123)
        process.is_alive.return_value = False
        context = Mock()
        context.Process.return_value = process
        context.Pipe.side_effect = (
            (Mock(spec=("close",)), Mock(spec=("close",))),
            (Mock(spec=("close",)), Mock(spec=("close",))),
        )
        with (
            patch.object(worker_module, "get_context", return_value=context),
            patch.object(worker_module, "Watchdog"),
            patch.object(worker_module, "ExecutionDeadline"),
        ):
            worker = Worker(Plugin(CONFIG, read, Counter()), Limits().values)
        self.assertFalse(worker._process_closed)
        return worker, process

    def fail_worker_close(self, worker, process, stage):
        failure = OSError(f"injected process {stage} failure")
        with (
            patch.object(process, "is_alive", return_value=stage == "kill"),
            patch.object(process, stage, side_effect=failure) as failed_operation,
            self.assertRaises(OSError) as caught,
        ):
            worker.close()
        self.assertIs(caught.exception, failure)
        failed_operation.assert_called_once_with()
        self.assertFalse(worker._process_closed)
        process.close.assert_not_called()
        worker._monitor.close.assert_called_once_with()
        worker._execution.close.assert_called_once_with()
        worker._port.close.assert_called_once_with()

    def test_worker_close_is_idempotent_after_success_and_partial_failure(self):
        for stage in (None, "kill", "close"):
            with self.subTest(failed_stage=stage):
                worker, process = self.make_worker()
                if stage is not None:
                    self.fail_worker_close(worker, process, stage)
                worker.close()
                self.assertTrue(worker._process_closed)
                process.close.assert_called_once_with()
                completed_calls = list(process.mock_calls)
                worker.close()
                worker.close()
                self.assertTrue(worker._process_closed)
                self.assertEqual(process.mock_calls, completed_calls)


class RealWorkerCloseTests(TestCase):
    """Exercise repeated close with real spawn, monitors, pipes, and termination."""

    def test_close_three_times_after_boot(self):
        self._check_repeated_close(kill_child=False)

    def test_close_three_times_after_child_killed(self):
        self._check_repeated_close(kill_child=True)

    def _check_repeated_close(self, *, kill_child):
        reference = new()
        try:
            expected = Codec(()).encode(reference.snapshot())
        finally:
            reference.close()

        worker = Worker(Plugin(CONFIG, read, Counter()), Limits().values)
        process = worker._process
        pid = worker.pid
        monitors = (worker._monitor, worker._execution)
        ports = (worker._port, worker._execution._port)
        try:
            self.assertEqual(worker.boot(None, (), 5000), expected)
            self.assertGreater(pid, 0)
            self.assertTrue(process.is_alive())
            self.assertTrue(all(monitor._thread.is_alive() for monitor in monitors))
            self.assertTrue(all(not port.closed for port in ports))
            if kill_child:
                process.kill()
                process.join(5)
                self.assertFalse(process.is_alive(), "killed child did not exit")
                self.assertIsNotNone(process.exitcode)
                self.assertNotEqual(process.exitcode, 0)

            for attempt in range(1, 4):
                with self.subTest(close_attempt=attempt):
                    # Do not suppress exceptions, including ValueError from a closed Process.
                    worker.close()
                    self.assertTrue(worker._process_closed)
                    self.assertTrue(process._closed)
                    self.assertTrue(all(not monitor._thread.is_alive() for monitor in monitors))
                    self.assertTrue(all(port.closed for port in ports))
                    # Other concurrent tests may own unrelated children.
                    self.assertNotIn(pid, [child.pid for child in active_children()])
        finally:
            # Independent cleanup also reclaims resources if repeated close regresses.
            for monitor in monitors:
                monitor.close()
            for port in ports:
                port.close()
            if not process._closed:
                if process.is_alive():
                    process.kill()
                process.join(5)
                process.close()


class WorkerFaults(TestCase):
    def test_late_parent_exit_does_not_interrupt_worker_cleanup(self):
        port, control = Mock(), Mock()
        port.recv_bytes.side_effect = EOFError
        with (
            patch.object(worker_module, "Thread") as thread,
            patch.object(worker_module, "parent_process") as parent,
            patch.object(worker_module, "os") as system,
        ):
            worker_module.serve(port, control, Plugin(CONFIG, read, Counter()), Limits().values)
            port.close.assert_called_once_with()
            control.close.assert_called_once_with()
            thread.return_value.start.assert_called_once_with()
            # Delay the monitor until EOF has already returned control to multiprocessing.
            watcher = thread.call_args.kwargs
            watcher["target"](*watcher.get("args", ()))
            parent.return_value.join.assert_called_once_with()
            system._exit.assert_not_called()

    def test_parent_exit_stops_active_worker(self):
        def run_monitor():
            watcher = thread.call_args.kwargs
            watcher["target"](*watcher.get("args", ()))

        with (
            patch.object(worker_module, "Thread") as thread,
            patch.object(worker_module, "parent_process") as parent,
            patch.object(worker_module, "os") as system,
        ):
            thread.return_value.start.side_effect = run_monitor
            system._exit.side_effect = SystemExit(79)
            with self.assertRaises(SystemExit) as stopped:
                worker_module.serve(Mock(), Mock(), Plugin(CONFIG, read, Counter()), Limits().values)
            parent.return_value.join.assert_called_once_with()
            system._exit.assert_called_once_with(79)
            self.assertEqual(stopped.exception.code, 79)

    def test_second_monitor_start_failure_cleans_started_resources(self):
        context = get_context("spawn")
        ports, processes, monitors = [], [], []
        real_monitor = worker_module.Watchdog
        real_start = Thread.start
        failure = RuntimeError("injected execution thread start failure")
        failed_threads = []

        def capture_pipe(*args, **kwargs):
            pair = context.Pipe(*args, **kwargs)
            ports.extend(pair)
            return pair

        def capture_process(*args, **kwargs):
            process = context.Process(*args, **kwargs)
            processes.append(process)
            return process

        def capture_monitor(*args, **kwargs):
            monitor = real_monitor(*args, **kwargs)
            monitors.append(monitor)
            return monitor

        def fail_execution_start(thread):
            if thread.name == "blind-fate-execution":
                failed_threads.append(thread)
                raise failure
            return real_start(thread)

        context_view = SimpleNamespace(Pipe=capture_pipe, Process=capture_process)
        try:
            with (
                patch.object(worker_module, "get_context", return_value=context_view),
                patch.object(worker_module, "Watchdog", side_effect=capture_monitor),
                patch.object(Thread, "start", fail_execution_start),
                self.assertRaises(RuntimeError) as caught,
            ):
                Worker(Plugin(CONFIG, read, Counter()), Limits().values)
            self.assertIs(caught.exception, failure)
            self.assertEqual(len(failed_threads), 1)
            self.assertEqual(len(processes), 1)
            self.assertEqual(len(monitors), 1)
            self.assertEqual(len(ports), 4)
            self.assertFalse(monitors[0]._thread.is_alive())
            self.assertTrue(processes[0]._closed)
            self.assertTrue(all(port.closed for port in ports))
        finally:
            # Also reclaim resources when this test runs against a broken constructor.
            self._cleanup_constructor(ports, processes, monitors)

    def _cleanup_constructor(self, ports, processes, monitors):
        for monitor in monitors:
            monitor.close()
        for process in processes:
            if not process._closed:
                if process.is_alive():
                    process.kill()
                process.join(5)
                process.close()
        for port in ports:
            port.close()

    def test_kill_error_cancels_execution_monitor_before_raising(self):
        self._check_close_failure(OSError("injected kill failure"))

    def test_still_alive_after_kill_cancels_execution_monitor(self):
        self._check_close_failure(None)

    def _check_close_failure(self, failure):
        context = get_context("spawn")
        entered, release = context.Event(), context.Event()
        plugin = Plugin(CONFIG, BlockingDecoder(entered, release), Counter())
        worker = Worker(plugin, Limits().values)
        process = worker._process
        real_kill, real_join = process.kill, process.join
        errors = []
        closer = None

        def attempt_close():
            try:
                worker.close()
            except Exception as exc:
                errors.append(exc)

        try:
            worker.boot(None, (), 5000)
            # Keep the child inside an active calculation despite closing its data pipe.
            worker._port.send((60000, (sample(1),)))
            self.assertTrue(entered.wait(5), "decoder did not enter its blocking section")
            with (
                patch.object(process, "join"),
                patch.object(process, "is_alive", return_value=True),
                patch.object(process, "kill", side_effect=failure) as kill,
            ):
                closer = Thread(target=attempt_close, daemon=True, name="test-worker-close")
                closer.start()
                closer.join(3)
                self.assertFalse(closer.is_alive(), "close waited for the live control writer")
                kill.assert_called_once_with()
                self.assertEqual(len(errors), 1)
                if failure is not None:
                    self.assertIs(errors[0], failure)
                else:
                    self.assertIsInstance(errors[0], WorkerLostError)
                    self.assertEqual(str(errors[0]), "worker_exit_failed")
                self.assertFalse(worker._monitor._thread.is_alive())
                self.assertFalse(worker._execution._thread.is_alive())
                self.assertTrue(worker._execution._port.closed)
                self.assertTrue(worker._port.closed)
            self.assertTrue(process.is_alive(), "fault injection unexpectedly stopped the child")
        finally:
            # Restore and use the real process methods even if a test assertion fails.
            if not process._closed:
                if process.is_alive():
                    real_kill()
                real_join(5)
            # A killed waiter can leave multiprocessing synchronization unusable.
            # Never signal its Event after terminating the process.
            if closer is not None:
                closer.join(5)
            worker._monitor.close()
            worker._execution.close()
            worker._port.close()
            if not process._closed:
                process.close()

    def test_invalid_start_frames_fail_closed(self):
        for frame in (b"", b"x", b"x" * 7, b"x" * 9):
            with self.subTest(length=len(frame)):
                self._check_invalid_control((frame,))

    def test_nonempty_completion_fails_closed(self):
        end = (perf_counter_ns() + 60_000_000_000).to_bytes(8)
        self._check_invalid_control((end, b"x"))

    def _check_invalid_control(self, frames):
        receiver, sender = get_context("spawn").Pipe(duplex=False)
        terminated = Event()
        monitor = ExecutionDeadline(receiver, terminated.set)
        try:
            for frame in frames:
                sender.send_bytes(frame)
            self.assertTrue(terminated.wait(3), "control protocol failure did not expire the worker")
            monitor._thread.join(3)
            self.assertFalse(monitor._thread.is_alive())
            with self.assertRaises(WorkerLostError) as caught:
                monitor.check()
            self.assertNotIsInstance(caught.exception, DeadlineError)
            with self.assertRaises(WorkerLostError):
                monitor.confirm()
        finally:
            sender.close()
            monitor.close()

    def test_execution_close_cancels_with_control_writer_still_open(self):
        for active in (False, True):
            with self.subTest(active=active):
                self._check_monitor_cancellation(active)

    def _check_monitor_cancellation(self, active):
        receiver, sender = get_context("spawn").Pipe(duplex=False)
        terminated = Event()
        monitor = ExecutionDeadline(receiver, terminated.set)
        closer = Thread(target=monitor.close, daemon=True, name="test-execution-close")
        try:
            if active:
                sender.send_bytes((perf_counter_ns() + 60_000_000_000).to_bytes(8))
            closer.start()
            closer.join(3)
            self.assertFalse(closer.is_alive(), "cancellation waited for control EOF")
            self.assertFalse(monitor._thread.is_alive())
            self.assertTrue(receiver.closed)
            self.assertFalse(sender.closed)
            self.assertFalse(terminated.is_set(), "cancellation was reported as expiration")
            with self.assertRaises(WorkerLostError):
                monitor.confirm()
        finally:
            sender.close()
            closer.join(3)
            monitor.close()
