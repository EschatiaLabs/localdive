"""Keep a task inside its limits: the windows of one app and a number of actions."""

from __future__ import annotations

from localdive.agent.result import CommandFailed
from localdive.agent.targets import window_named
from localdive.perception.windows import Window, WindowSource


class ActionBudget:
    """Counts the actions of one task and refuses the one after the limit. 0: no limit.

    It sits in the executor, below every model, so commands that need no model count as well.
    """

    def __init__(self, limit: int = 0) -> None:
        if limit < 0:
            raise ValueError("max_actions must not be negative")
        self.limit = limit
        self.spent = 0

    def spend(self) -> None:
        if self.limit and self.spent >= self.limit:
            raise CommandFailed(
                f"Reached the {self.limit}-action limit",
                "limit",
                fix="Split the task into smaller commands, or raise max_actions.",
            )
        self.spent += 1


class ScopedWindows:
    """A window source whose target is always a window of one app.

    The app is matched by the name the window source reports, ignoring case: the file description
    on Windows, the owner name on macOS and the window class on Linux. Every other call goes to the
    source unchanged, so the executor and the finder aim at the app without knowing about the scope.
    """

    def __init__(self, source: WindowSource, app: str) -> None:
        if not app.strip():
            raise ValueError("An app name is required")
        self.source = source
        self.app = app.strip()

    def matches(self, window: Window) -> bool:
        return (
            not window.own
            and not window.launcher
            and window.app.strip().casefold() == self.app.casefold()
        )

    def windows(self) -> list[Window]:
        return self.source.windows()

    def target(self) -> Window | None:
        found = [window for window in self.source.windows() if self.matches(window)]
        return next((window for window in found if window.focused), found[0] if found else None)

    def activate(self, window: Window) -> bool:
        self.require(window)
        return self.source.activate(window)

    def close(self, window: Window) -> bool:
        self.require(window)
        return self.source.close(window)

    def minimize(self, window: Window) -> bool:
        self.require(window)
        return self.source.minimize(window)

    def require(self, window: Window) -> None:
        """Refuse a window of another app. A window without a title is named by its app."""
        if not self.matches(window):
            raise CommandFailed(
                f"{window.title or window.app} is not a window of {self.app}, so nothing was done.",
                "not_found",
                f"The task stays in {self.app}, and this window belongs to {window.app}.",
                f"Name a window of {self.app}, or run the task without --app.",
            )

    def bring_forward(self) -> Window:
        """Return the app's window in front, raising it first when another app is in front."""
        window = self.target()
        if window is None:
            raise CommandFailed(
                f"{self.app} has no open window, so nothing was done.",
                "not_found",
                fix=self._open_apps_fix(),
            )
        if window.focused:
            return window
        if not self.source.activate(window):
            raise CommandFailed(
                f"{self.app} could not be brought to the front, so nothing more was done.",
                "needs_user",
                fix=f"Bring {self.app} to the front yourself and run the task again.",
            )
        return self.target() or window

    def _open_apps_fix(self) -> str:
        names = sorted(
            {
                window.app.strip()
                for window in self.source.windows()
                if window.app.strip() and not window.own and not window.launcher
            },
            key=str.casefold,
        )
        fix = f"Open {self.app} first, or check the name given to --app."
        if names:
            fix += f" Apps with a window now: {', '.join(names)}."
        return fix


def check_scope(source: WindowSource, window: Window) -> None:
    """Refuse a window outside the app of a scoped source, before anything is done to it.

    The dry run asks as well, so that it gives the answer the real run would.
    """
    if isinstance(source, ScopedWindows):
        source.require(window)


def named_window(source: WindowSource, name: str, windows: list[Window]) -> Window | None:
    """The window with this name, a window of the scoped app first.

    A window of another app with the same title comes later in the list, so it must not win.
    """
    if isinstance(source, ScopedWindows):
        inside = [window for window in windows if source.matches(window)]
        if (found := window_named(name, inside)) is not None:
            return found
    return window_named(name, windows)


def scoped(source: WindowSource, app: str | None) -> WindowSource:
    """Return source limited to app, or source itself when no app is named."""
    return ScopedWindows(source, app) if app and app.strip() else source
