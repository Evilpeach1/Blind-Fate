"""Independent entry points for exercising Pluggy in separate processes."""

import os
from pathlib import Path
from time import sleep

from blind_fate_hooks.events import hookimpl


@hookimpl
def after_commit(result):
    print(result.entry.offset, result.status, flush=True)


class Failure:
    @hookimpl
    def after_commit(self, result):
        raise RuntimeError("failed")


class Wrapped:
    @hookimpl(wrapper=True)
    def after_commit(self, result):
        print("before", result.entry.offset)
        yield
        print("after", result.entry.offset)


class Aliased:
    @hookimpl(specname="after_commit")
    def notify(self, result):
        raise AssertionError("aliased hook must not execute")


class Blocked:
    @hookimpl
    def after_commit(self, result):
        Path(os.environ["TEST_READY"]).write_text(str(result.entry.offset), "utf8")
        sleep(60)


class Wrong:
    @hookimpl
    def after_commit(self, other):
        raise AssertionError("must not execute")


class Async:
    @hookimpl
    async def after_commit(self, result):
        raise AssertionError("must not execute")


class Default:
    @hookimpl
    def after_commit(self, result=None):
        raise AssertionError("must not execute")


class Missing:
    @hookimpl
    def after_commit(self):
        raise AssertionError("must not execute")


class Deferred:
    @hookimpl
    def after_commit(self, result):
        return asynchronous.after_commit(result)


class Crash:
    @hookimpl
    def after_commit(self, result):
        os._exit(37)


failure = Failure()
wrapped = Wrapped()
aliased = Aliased()
blocked = Blocked()
wrong = Wrong()
asynchronous = Async()
default = Default()
missing = Missing()
deferred = Deferred()
crash = Crash()
