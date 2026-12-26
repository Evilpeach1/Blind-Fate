"""Pluggy hooks for reading committed results outside the application."""

from pluggy import HookimplMarker, HookspecMarker

PROJECT = "blind_fate_events_v1"
GROUP = "blind_fate.events.v1"
hookimpl = HookimplMarker(PROJECT)
hookspec = HookspecMarker(PROJECT)


class Specification:
    @hookspec
    def after_commit(self, result: object) -> None:
        """Receive one committed result. The return value is ignored."""
