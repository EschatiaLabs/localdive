"""The practice clips: 60 short sentences, 48 to learn from and 12 to test with."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from localdive.lips import home
from localdive.lips.reader import DATA, Take


def sentences() -> list[tuple[str, str]]:
    """The name and the text of each one. The tests are spread over the whole practice."""
    groups: dict[str, list[tuple[str, str]]] = {"train": [], "test": []}
    for line in (DATA / "practice.tsv").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            group, text = line.split("\t")
            groups[group].append((f"{group}-{len(groups[group]) + 1:02}", text))
    train, test = groups["train"], groups["test"]
    every = len(train) // len(test)
    mixed = []
    for i, item in enumerate(test):
        mixed += [*train[i * every : (i + 1) * every], item]
    return mixed + train[len(test) * every :]


class Clips:
    def __init__(self, folder: Path | None = None) -> None:
        self.folder = folder or home() / "practice"

    def save(self, name: str, text: str, mouth: np.ndarray) -> None:
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        part = self.folder / f"{name}.part"
        with part.open("wb") as file:
            np.savez_compressed(file, text=np.array(text), mouth=mouth)
        part.replace(self.folder / f"{name}.npz")

    def load(self, name: str, text: str) -> Take | None:
        """None when there is no clip of this sentence, or not a whole one."""
        try:
            with np.load(self.folder / f"{name}.npz", allow_pickle=False) as stored:
                take = Take(str(stored["text"]), stored["mouth"])
        except (OSError, ValueError, KeyError, EOFError):
            return None
        return take if take.text == text and take.mouth.shape[1:] == (96, 96) else None

    def missing(self) -> list[tuple[str, str]]:
        return [(name, text) for name, text in sentences() if self.load(name, text) is None]

    def takes(self, group: str) -> list[Take]:
        found = (self.load(name, text) for name, text in sentences() if name.startswith(group))
        return [take for take in found if take is not None]

    def delete(self) -> int:
        files = [self.folder / f"{name}.npz" for name, _ in sentences()]
        there = [file for file in files if file.is_file()]
        for file in there:
            file.unlink()
        return len(there)
