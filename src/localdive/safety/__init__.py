from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from localdive.safety.killswitch import KillSwitch, PausedError, StoppedError
    from localdive.safety.policy import PolicyDecision, SafetyPolicy
    from localdive.safety.takeover import TakeoverWatcher

__all__ = [
    "KillSwitch",
    "PausedError",
    "PolicyDecision",
    "SafetyPolicy",
    "StoppedError",
    "TakeoverWatcher",
]

_EXPORTS: dict[str, tuple[str, str]] = {
    "KillSwitch": ("localdive.safety.killswitch", "KillSwitch"),
    "PausedError": ("localdive.safety.killswitch", "PausedError"),
    "StoppedError": ("localdive.safety.killswitch", "StoppedError"),
    "PolicyDecision": ("localdive.safety.policy", "PolicyDecision"),
    "SafetyPolicy": ("localdive.safety.policy", "SafetyPolicy"),
    "TakeoverWatcher": ("localdive.safety.takeover", "TakeoverWatcher"),
}


def __getattr__(name: str) -> Any:
    target = _EXPORTS.get(name)
    if target is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    import importlib

    module_name, attr_name = target
    return getattr(importlib.import_module(module_name), attr_name)


def __dir__() -> list[str]:
    return sorted({*globals(), *__all__})
