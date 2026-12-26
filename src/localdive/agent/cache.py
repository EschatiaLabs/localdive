"""A small prefix tree for cached agent observations.

The serving engine owns the KV cache. This tree is the client-side equivalent for cached
observations: a prefix shared by several lookups (the window, view and accessibility tree)
is stored once, and each target is a branch below it. That lets one screen keep several
grounded actions without copying the state for each one.
"""

from __future__ import annotations

from collections import OrderedDict
from typing import Any


class _Node:
    __slots__ = ("children", "value", "has_value")

    def __init__(self) -> None:
        self.children: dict[str, _Node] = {}
        self.value: Any = None
        self.has_value = False


class RadixCache:
    """A bounded prefix cache keyed by a tuple of path parts."""

    def __init__(self, max_entries: int = 128) -> None:
        if max_entries < 1:
            raise ValueError("max_entries must be positive")
        self._root = _Node()
        self._order: OrderedDict[tuple[str, ...], None] = OrderedDict()
        self._max_entries = max_entries
        self.hits = 0
        self.misses = 0

    def __len__(self) -> int:
        return len(self._order)

    def get(self, path: tuple[str, ...]) -> Any | None:
        node = self._root
        for part in path:
            node = node.children.get(part)
            if node is None:
                self.misses += 1
                return None
        if not node.has_value:
            self.misses += 1
            return None
        self.hits += 1
        self._order.move_to_end(path)
        return node.value

    def put(self, path: tuple[str, ...], value: Any) -> None:
        if not path:
            raise ValueError("A cache path needs at least one part")
        node = self._root
        for part in path:
            node = node.children.setdefault(part, _Node())
        node.value = value
        node.has_value = True
        if path in self._order:
            self._order.move_to_end(path)
        else:
            self._order[path] = None
            if len(self._order) > self._max_entries:
                self._evict()

    def _evict(self) -> None:
        path, _ = self._order.popitem(last=False)
        node = self._root
        chain: list[tuple[_Node, str]] = []
        for part in path:
            chain.append((node, part))
            node = node.children[part]
        node.has_value = False
        node.value = None
        for parent, part in reversed(chain):
            child = parent.children[part]
            if child.has_value or child.children:
                break
            del parent.children[part]

    def clear(self) -> None:
        self._root = _Node()
        self._order.clear()
