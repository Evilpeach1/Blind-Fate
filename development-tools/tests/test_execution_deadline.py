"""Execution monitoring must remain independent of main-result consumption."""

import threading
from contextlib import contextmanager
from multiprocessing import get_context
from threading import Event, Thread
from time import perf_counter_ns
from unittest import TestCase
from unittest.mock import patch

from blind_fate.runtime import DeadlineError, WorkerLostError
from blind_fate.runtime.deadline import ExecutionDeadline

WAIT_SECONDS = 10


class ObservedPort:
    """Use a real pipe with event gates around reads and timeout decisions."""

    def __init__(
        self,
        port,
        delay_first_read=False,
        *,
        delay_done_read=False,
        delay_timeout=False,
        delay_first_poll=False,
    ):
        self.port = port
        self.delay_first_read = delay_first_read
        self.delay_done_read = delay_done_read
        self.delay_timeout = delay_timeout
        self.delay_first_poll = delay_first_poll
        self.read_entered = Event()
        self.release_read = Event()
        self.started = Event()
        self.done = Event()
        self.done_read_entered = Event()
        self.release_done = Event()
        self.timeout_entered = Event()
        self.release_timeout = Event()
        self.poll_entered = Event()
        self.release_first_poll = Event()
        self.closed = Event()
        self.poll_timeouts = []

    def recv_bytes(self, maxlength=None):
        if self.delay_first_read:
            self.delay_first_read = False
            self.read_entered.set()
            self.wait_for_gate(self.release_read)
        data = self.port.recv_bytes(maxlength)
        if data:
            self.started.set()
        else:
            if self.delay_done_read:
                self.done_read_entered.set()
                self.wait_for_gate(self.release_done)
            self.done.set()
        return data

    def poll(self, timeout=0.0):
        self.poll_timeouts.append(timeout)
        self.poll_entered.set()
        if self.delay_first_poll:
            self.delay_first_poll = False
            self.wait_for_gate(self.release_first_poll)
        ready = self.port.poll(timeout)
        if self.delay_timeout and self.started.is_set() and not ready:
            self.timeout_entered.set()
            self.wait_for_gate(self.release_timeout)
        return ready

    @staticmethod
    def wait_for_gate(gate):
        if not gate.wait(WAIT_SECONDS):
            raise TimeoutError("test did not release monitor gate")

    def close(self):
        self.port.close()
        self.closed.set()


class ExecutionDeadlineTests(TestCase):
    def setUp(self):
        self.close_calls = {}

    @contextmanager
    def monitor_errors(self):
        errors = []
        owned_threads = []
        previous_hook = threading.excepthook

        def make_thread(*args, **kwargs):
            thread = Thread(*args, **kwargs)
            owned_threads.append(thread)
            return thread

        def observe_error(args):
            if any(args.thread is thread for thread in owned_threads):
                errors.append(args.exc_value)
            else:
                previous_hook(args)

        with patch.object(threading, "excepthook", observe_error):
            yield make_thread, errors

    @contextmanager
    def monitor(
        self, *, delay_first_read=False, delay_done_read=False, delay_timeout=False, delay_first_poll=False
    ):
        receiver, sender = get_context("spawn").Pipe(duplex=False)
        port = ObservedPort(
            receiver,
            delay_first_read,
            delay_done_read=delay_done_read,
            delay_timeout=delay_timeout,
            delay_first_poll=delay_first_poll,
        )
        expired = Event()
        with self.monitor_errors() as (make_thread, errors):
            deadline = None
            try:
                # Record ownership before start(), including immediate failures.
                with patch("blind_fate.runtime.deadline.Thread", side_effect=make_thread):
                    deadline = ExecutionDeadline(port, expired.set)
                yield deadline, sender, port, expired
            finally:
                sender.close()
                port.release_read.set()
                port.release_done.set()
                port.release_timeout.set()
                port.release_first_poll.set()
                if deadline is None:
                    port.close()
                else:
                    self.finish_monitor(deadline, port)
                self.assertEqual(errors, [], "unhandled execution monitor exception")

    def finish_monitor(self, deadline, port):
        exited_before_close = True
        if deadline not in self.close_calls:
            # EOF tests must observe natural monitor exit before cancellation.
            deadline._thread.join(WAIT_SECONDS)
            exited_before_close = not deadline._thread.is_alive()
            self.call_in_background(deadline.close, closes=deadline)
        closer, errors = self.close_calls[deadline]
        try:
            self.join_call(closer)
            self.join_call(deadline._thread)
            self.assertTrue(exited_before_close, "execution monitor did not exit after EOF")
            self.assertEqual(errors, [], "monitor close failed")
        finally:
            # A finished closer cannot race the fixture's fallback cleanup.
            if not closer.is_alive() and not port.closed.is_set():
                port.close()

    def join_call(self, thread):
        thread.join(WAIT_SECONDS)
        self.assertFalse(thread.is_alive(), "background call did not exit")

    def call_in_background(self, callback, *, closes=None):
        finished = Event()
        errors = []

        def run():
            try:
                callback()
            except BaseException as error:
                # Propagate background failures through assertions on the caller.
                errors.append(error)
            finally:
                finished.set()

        thread = Thread(target=run, daemon=True)
        if closes is not None:
            self.assertNotIn(closes, self.close_calls, "monitor already has a close owner")
            self.close_calls[closes] = thread, errors
        self.addCleanup(self.join_call, thread)
        thread.start()
        return finished, errors

    @contextmanager
    def observing_signal(self, signal):
        self.assertTrue(signal.acquire(timeout=WAIT_SECONDS), "condition lock was not released")
        try:
            yield
        finally:
            signal.release()

    @contextmanager
    def waiting_confirmation(self, deadline):
        waiting = Event()
        signal = deadline._signal
        original_wait = signal.wait

        def observed_wait(timeout=None):
            waiting.set()
            return original_wait(timeout)

        # Delegate to the real Condition. Acquiring its lock after the event
        # proves confirm reached wait and released the lock, without a sleep.
        with patch.object(signal, "wait", observed_wait):
            finished, errors = self.call_in_background(deadline.confirm)
            self.assertTrue(waiting.wait(WAIT_SECONDS), "confirm did not wait for done")
            with self.observing_signal(signal):
                self.assertFalse(finished.is_set(), "confirm returned before monitor confirmation")
            yield finished, errors

    def test_background_call_records_system_exit(self):
        error = SystemExit("background exit")

        def exit_call():
            raise error

        finished, errors = self.call_in_background(exit_call)
        self.assertTrue(finished.wait(WAIT_SECONDS), "background call did not finish")
        self.assertEqual(errors, [error])

    def test_fixture_reports_immediate_monitor_exception_and_restores_hook(self):
        previous_hook = threading.excepthook
        with (
            self.assertRaisesRegex(AssertionError, "unhandled execution monitor exception"),
            patch.object(ObservedPort, "poll", side_effect=SystemExit("monitor exit")),
            self.monitor(),
        ):
            pass
        self.assertIs(threading.excepthook, previous_hook)

    def test_monitor_hook_forwards_unrelated_thread_with_same_name(self):
        error = SystemExit("unrelated thread exit")
        forwarded = []

        def exit_call():
            raise error

        with patch.object(threading, "excepthook", forwarded.append):
            previous_hook = threading.excepthook
            with self.monitor_errors() as (make_thread, errors):
                # Matching names do not establish monitor ownership.
                owned = make_thread(target=lambda: None, daemon=True, name="blind-fate-execution")
                unrelated = Thread(target=exit_call, daemon=True, name=owned.name)
                self.addCleanup(self.join_call, unrelated)
                unrelated.start()
                self.join_call(unrelated)
            self.assertIs(threading.excepthook, previous_hook)
        self.assertEqual(errors, [])
        self.assertEqual(len(forwarded), 1)
        self.assertIs(forwarded[0].thread, unrelated)
        self.assertIs(forwarded[0].exc_value, error)

    def test_expires_without_any_main_result_receiver(self):
        result_receiver, result_sender = get_context("spawn").Pipe(duplex=False)
        try:
            # Leave a result queued and never call recv on the main-result pipe.
            result_sender.send_bytes(b"unconsumed result")
            with self.monitor() as (deadline, sender, port, expired):
                sender.send_bytes((perf_counter_ns() + 100_000_000).to_bytes(8))
                self.assertTrue(port.started.wait(WAIT_SECONDS), "start was not received")
                # Synchronization bound only, with no short elapsed-time assertion.
                # In particular check() is not called until the callback has fired.
                self.assertTrue(expired.wait(WAIT_SECONDS), "expiry callback was not called")
                self.assertTrue(result_receiver.poll(), "the main result was unexpectedly consumed")
                self.assertFalse(port.done.is_set())
                for _ in range(2):
                    with self.assertRaisesRegex(DeadlineError, "^worker_deadline$"):
                        deadline.check()
        finally:
            result_sender.close()
            result_receiver.close()

    def test_normal_start_done_cycles_do_not_expire(self):
        with self.monitor() as (deadline, sender, port, expired):
            for _ in range(3):
                port.done.clear()
                sender.send_bytes((perf_counter_ns() + 60_000_000_000).to_bytes(8))
                sender.send_bytes(b"")
                self.assertTrue(port.done.wait(WAIT_SECONDS), "done was not received")
                deadline.check()
            sender.close()
        self.assertFalse(expired.is_set())
        deadline.check()

    def test_queued_done_survives_delayed_read_after_deadline(self):
        with self.monitor(delay_first_read=True) as (deadline, sender, port, expired):
            sender.send_bytes(perf_counter_ns().to_bytes(8))
            self.assertTrue(port.read_entered.wait(WAIT_SECONDS), "reader did not reach the gate")
            # Both messages queue while the reader is paused. The deadline has
            # already passed when the gate opens, so poll(0) must still read done.
            sender.send_bytes(b"")
            port.release_read.set()
            self.assertTrue(port.done.wait(WAIT_SECONDS), "queued done was not received")
            sender.close()
        self.assertIn(0.0, port.poll_timeouts)
        self.assertTrue(port.done.is_set())
        self.assertFalse(expired.is_set())
        deadline.check()

    def test_queued_done_after_empty_poll_survives_monitor_delay(self):
        with (
            patch("blind_fate.runtime.deadline.perf_counter_ns", return_value=0) as clock,
            self.monitor(delay_timeout=True) as (deadline, sender, port, expired),
        ):
            sender.send_bytes((1_000_000_000).to_bytes(8))
            self.assertTrue(port.timeout_entered.wait(WAIT_SECONDS), "empty poll gate was not reached")
            # The poll returned empty before the deadline. Queue done while the
            # monitor is paused, then resume it after the original deadline.
            clock.return_value = 500_000_000
            sender.send_bytes(b"")
            clock.return_value = 2_000_000_000
            with self.waiting_confirmation(deadline) as (finished, errors):
                port.release_timeout.set()
                self.assertTrue(finished.wait(WAIT_SECONDS), "queued done did not wake confirm")
                self.assertEqual(errors, [])
            self.assertTrue(port.done.is_set())
            self.assertFalse(expired.is_set())
            self.assertIn(0.0, port.poll_timeouts)
            self.assertEqual(deadline._completed_count, 1)
            self.assertEqual(deadline._confirmed_count, 1)
            deadline.check()

    def test_empty_final_poll_expires_without_extending_original_deadline(self):
        with (
            patch("blind_fate.runtime.deadline.perf_counter_ns", return_value=0) as clock,
            self.monitor(delay_timeout=True) as (deadline, sender, port, expired),
        ):
            sender.send_bytes((1_000_000_000).to_bytes(8))
            self.assertTrue(port.timeout_entered.wait(WAIT_SECONDS), "empty poll gate was not reached")
            clock.return_value = 1_000_000_000
            # Keep the clock fixed at the original deadline. Resetting the
            # budget would leave confirm waiting forever in this scenario.
            with self.waiting_confirmation(deadline) as (finished, errors):
                port.release_timeout.set()
                self.assertTrue(finished.wait(WAIT_SECONDS), "original deadline did not wake confirm")
                self.assertEqual(len(errors), 1)
                self.assertIsInstance(errors[0], DeadlineError)
                self.assertEqual(str(errors[0]), "worker_deadline")
            self.assertTrue(expired.is_set())
            self.assertFalse(port.done.is_set())
            self.assertIn(0.0, port.poll_timeouts)
            self.assertEqual(deadline._completed_count, 0)
            self.assertEqual(deadline._confirmed_count, 0)

    def test_confirm_wakes_only_after_each_done_is_observed(self):
        with self.monitor(delay_done_read=True) as (deadline, sender, port, expired):
            for _ in range(3):
                port.started.clear()
                port.done.clear()
                port.done_read_entered.clear()
                port.release_done.clear()
                sender.send_bytes((perf_counter_ns() + 60_000_000_000).to_bytes(8))
                self.assertTrue(port.started.wait(WAIT_SECONDS), "start was not received")
                with self.waiting_confirmation(deadline) as (finished, errors):
                    sender.send_bytes(b"")
                    self.assertTrue(port.done_read_entered.wait(WAIT_SECONDS), "done gate was not reached")
                    with self.observing_signal(deadline._signal):
                        self.assertFalse(finished.is_set(), "unobserved done released confirm")
                    port.release_done.set()
                    self.assertTrue(finished.wait(WAIT_SECONDS), "done did not wake confirm")
                    self.assertEqual(errors, [])
                self.assertTrue(port.done.is_set())
                deadline.check()
            self.assertFalse(expired.is_set())

    def test_confirm_cannot_pass_between_poll_timeout_and_expired_event(self):
        with self.monitor(delay_timeout=True) as (deadline, sender, port, expired):
            sender.send_bytes(perf_counter_ns().to_bytes(8))
            self.assertTrue(port.timeout_entered.wait(WAIT_SECONDS), "timeout gate was not reached")
            # poll has decided False, but the monitor has not set _expired yet.
            deadline.check()
            self.assertFalse(expired.is_set())
            with self.waiting_confirmation(deadline) as (finished, errors):
                port.release_timeout.set()
                self.assertTrue(finished.wait(WAIT_SECONDS), "timeout did not wake confirm")
                self.assertEqual(len(errors), 1)
                self.assertIsInstance(errors[0], DeadlineError)
                self.assertEqual(str(errors[0]), "worker_deadline")
            self.assertTrue(expired.is_set())
            self.assertFalse(port.done.is_set())

    def test_waiting_confirm_fails_on_eof_without_done(self):
        with self.monitor() as (deadline, sender, port, expired):
            sender.send_bytes((perf_counter_ns() + 60_000_000_000).to_bytes(8))
            self.assertTrue(port.started.wait(WAIT_SECONDS), "start was not received")
            with self.waiting_confirmation(deadline) as (finished, errors):
                sender.close()
                self.assertTrue(finished.wait(WAIT_SECONDS), "EOF did not wake confirm")
                self.assertEqual(len(errors), 1)
                self.assertIsInstance(errors[0], WorkerLostError)
                self.assertEqual(str(errors[0]), "worker_disconnected")
            self.join_call(deadline._thread)
            self.assertFalse(port.done.is_set())
            self.assertFalse(expired.is_set())

    def test_close_wakes_waiting_confirm_with_sender_still_open(self):
        with self.monitor() as (deadline, sender, port, expired):
            sender.send_bytes((perf_counter_ns() + 60_000_000_000).to_bytes(8))
            self.assertTrue(port.started.wait(WAIT_SECONDS), "start was not received")
            with self.waiting_confirmation(deadline) as (finished, errors):
                closed, close_errors = self.call_in_background(deadline.close, closes=deadline)
                self.assertTrue(closed.wait(WAIT_SECONDS), "close did not finish with confirm waiting")
                self.assertTrue(finished.wait(WAIT_SECONDS), "close did not wake confirm")
                self.assertEqual(close_errors, [])
                self.assertEqual(len(errors), 1)
                self.assertIsInstance(errors[0], WorkerLostError)
                self.assertEqual(str(errors[0]), "worker_disconnected")
            self.assertFalse(sender.closed)
            self.assertFalse(deadline._thread.is_alive())
            self.assertTrue(port.closed.is_set())
            self.assertFalse(port.done.is_set())
            self.assertFalse(expired.is_set())

    def test_done_before_eof_can_be_confirmed_only_once(self):
        with self.monitor(delay_done_read=True) as (deadline, sender, port, expired):
            sender.send_bytes((perf_counter_ns() + 60_000_000_000).to_bytes(8))
            sender.send_bytes(b"")
            self.assertTrue(port.done_read_entered.wait(WAIT_SECONDS), "done gate was not reached")
            sender.close()
            port.release_done.set()
            self.join_call(deadline._thread)
            self.assertTrue(port.done.is_set())

            finished, errors = self.call_in_background(deadline.confirm)
            self.assertTrue(finished.wait(WAIT_SECONDS), "queued done did not permit confirm after EOF")
            self.assertEqual(errors, [])

            finished, errors = self.call_in_background(deadline.confirm)
            self.assertTrue(finished.wait(WAIT_SECONDS), "extra confirm did not fail after EOF")
            self.assertEqual(len(errors), 1)
            self.assertIsInstance(errors[0], WorkerLostError)
            self.assertEqual(str(errors[0]), "worker_disconnected")
            self.assertFalse(expired.is_set())

    def test_close_cancels_active_deadline_with_sender_still_open(self):
        with self.monitor() as (deadline, sender, port, expired):
            sender.send_bytes((perf_counter_ns() + 60_000_000_000).to_bytes(8))
            self.assertTrue(port.started.wait(WAIT_SECONDS), "start was not received")
            port.poll_entered.clear()
            self.assertTrue(port.poll_entered.wait(WAIT_SECONDS), "active poll was not reached")
            finished, errors = self.call_in_background(deadline.close, closes=deadline)
            self.assertTrue(finished.wait(WAIT_SECONDS), "close waited for worker EOF or execution timeout")
            self.assertEqual(errors, [])
            self.assertFalse(sender.closed)
            self.assertFalse(deadline._thread.is_alive())
            self.assertTrue(port.closed.is_set())
            self.assertTrue(port.port.closed)
            self.assertFalse(port.done.is_set())
            self.assertFalse(expired.is_set())
            deadline.check()

    def test_eof_without_start_exits_without_expiring(self):
        with self.monitor(delay_first_poll=True) as (deadline, sender, port, expired):
            self.assertTrue(port.poll_entered.wait(WAIT_SECONDS), "initial poll gate was not reached")
            # On Windows, polling an already disconnected pipe can itself
            # report EOF as BrokenPipeError, before recv_bytes is reached.
            sender.close()
            port.release_first_poll.set()
        self.assertFalse(expired.is_set())
        self.assertFalse(port.started.is_set())
        self.assertFalse(port.done.is_set())
        self.assertFalse(deadline._thread.is_alive())
        deadline.check()

    def test_eof_while_waiting_for_done_exits_without_expiring(self):
        with self.monitor() as (deadline, sender, port, expired):
            sender.send_bytes((perf_counter_ns() + 60_000_000_000).to_bytes(8))
            self.assertTrue(port.started.wait(WAIT_SECONDS), "start was not received")
            sender.close()
        self.assertFalse(expired.is_set())
        self.assertFalse(port.done.is_set())
        self.assertFalse(deadline._thread.is_alive())
        deadline.check()

    def test_close_after_completion_releases_thread_and_endpoint(self):
        with self.monitor() as (deadline, sender, port, expired):
            sender.send_bytes((perf_counter_ns() + 60_000_000_000).to_bytes(8))
            sender.send_bytes(b"")
            self.assertTrue(port.done.wait(WAIT_SECONDS), "done was not received")
            sender.close()
            finished, errors = self.call_in_background(deadline.close, closes=deadline)
            self.assertTrue(finished.wait(WAIT_SECONDS), "close did not finish after completion")
            self.assertEqual(errors, [])
            self.assertFalse(deadline._thread.is_alive())
            self.assertTrue(port.closed.is_set())
            self.assertTrue(port.port.closed)
            self.assertFalse(expired.is_set())
            deadline.check()
