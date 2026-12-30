"""受控子进程在写入下一条时崩溃。父进程只留已确认的处理结果和快照。"""

import multiprocessing
import os
from unittest import TestCase

from blind_fate import Session

from .support import CONFIG, Counter, new, read, sample


def crash(conn, phase):
    def decoder(item):
        if item.sequence == 101 and phase == "inside_decode":
            os._exit(71)
        return read(item)

    s = new(decoder)
    results = [s.accept(sample(n)) for n in range(1, 101)]
    conn.send((results, s.snapshot()))
    s.accept(sample(101))
    os._exit(72)


class ProcessExit(TestCase):
    def test_recover_after_process_exits(self):
        ctx = multiprocessing.get_context("spawn")
        for phase, exit_code in (("inside_decode", 71), ("before_result_delivery", 72)):
            with self.subTest(phase=phase):
                receive, send = ctx.Pipe(duplex=False)
                child = ctx.Process(target=crash, args=(send, phase))
                child.start()
                send.close()
                try:
                    self.assertTrue(receive.poll(45))
                    rows, checkpoint = receive.recv()
                    child.join(45)
                    self.assertEqual(child.exitcode, exit_code)
                finally:
                    receive.close()
                    if child.is_alive():
                        child.terminate()
                        child.join()
                    child.close()
                active = Session.recover(CONFIG, read, Counter(), rows, expected=checkpoint)
                baseline = new()
                for n in range(1, 101):
                    baseline.accept(sample(n))
                for n in range(101, 109):
                    self.assertEqual(active.accept(sample(n)), baseline.accept(sample(n)))
                self.assertEqual(active.close(), baseline.close())
