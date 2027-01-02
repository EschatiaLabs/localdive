"""Reads mouth pictures with FLARE, and learns the face of one person.

Learning follows batanus/lip-dictation and SkySilent (both MIT): two small matrices next to every
linear layer of the encoder, and everything else stays as it is.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import sentencepiece
import torch
import torch.nn.functional as F
from torch import Tensor, nn

from localdive.lips import weights
from localdive.lips.check import Guess
from localdive.lips.model import EOS, UNKNOWN, Flare, positions, search

DATA = Path(__file__).parent / "data"
RANK, SCALE = 8, 2.0
ROUNDS = 8
_MEAN, _SPREAD = 0.421, 0.165

Pair = tuple[Tensor, Tensor]


@dataclass(frozen=True)
class Take:
    """A practice sentence and the mouth pictures of it."""

    text: str
    mouth: np.ndarray


@dataclass(frozen=True)
class Lesson:
    before: float
    """Share of the words of the test sentences that it read right."""
    after: float
    kept: bool
    """False when it read worse than before. Then nothing changes."""


class Words:
    """Text to tokens and back."""

    def __init__(self) -> None:
        model = (DATA / "spm_unigram1000.model").read_bytes()
        self._pieces = sentencepiece.SentencePieceProcessor(model_proto=model)
        lines = (DATA / "dict.wrd.txt").read_text(encoding="utf-8").splitlines()
        self._names = ["", "", "", "", *(line.split()[0] for line in lines if line.strip())]
        self._numbers = {name: i for i, name in enumerate(self._names) if name}

    def encode(self, text: str) -> list[int]:
        plain = " ".join(re.sub(r"[^a-z' ]", " ", text.lower()).split())
        pieces = self._pieces.encode(plain, out_type=str)
        return [self._numbers.get(piece, UNKNOWN) for piece in pieces]

    def decode(self, tokens: Sequence[int]) -> str:
        text = "".join(self._names[token] for token in tokens)
        return text.replace("\u2581", " ").strip().lower()


def wrong_words(said: str, read: str) -> int:
    """Words to change, add or take away."""
    a, b = said.split(), read.split()
    row = list(range(len(b) + 1))
    for i, word in enumerate(a, 1):
        last, row[0] = row[0], i
        for j, other in enumerate(b, 1):
            last, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, last + (word != other))
    return row[-1]


def _device() -> torch.device:
    if torch.cuda.is_available():
        return torch.device("cuda")
    return torch.device("mps" if torch.backends.mps.is_available() else "cpu")


def _picture(mouth: np.ndarray, random: np.random.Generator | None = None) -> Tensor:
    """The middle 88 x 88 of each picture. For learning, every time a little different."""
    top = left = 4
    if random is not None:
        top, left = (int(n) for n in random.integers(0, 9, 2))
    cut = np.ascontiguousarray(mouth[:, top : top + 88, left : left + 88])
    x = (torch.from_numpy(cut).float() / 255 - _MEAN) / _SPREAD
    if random is not None:
        if random.random() < 0.5:
            x = x.flip(-1)
        x = x * random.uniform(0.85, 1.15) + random.uniform(-0.3, 0.3)
        for _ in range(2):  # Short gaps, so that it leans on no single picture.
            start = int(random.integers(0, max(1, len(x) - 10)))
            x[start : start + int(random.integers(0, 11))] = x.mean()
    return x[None, None]


class Reader:
    """FLARE in memory. It takes about 1.5 GB."""

    def __init__(self, model: Path, learnt: Path, device: torch.device | None = None) -> None:
        self._device = device or _device()
        self._learnt = learnt
        self._words = Words()
        with torch.device("meta"):
            flare = Flare()
        stored = weights.load(model)
        state = {
            name: torch.from_numpy(stored[name].astype(np.float32)) for name in flare.state_dict()
        }
        flare.load_state_dict(state, assign=True)
        flare.decoder.positions = positions()  # They are not in the file.
        self._encoder = flare.encoder.to(self._device).eval().requires_grad_(False)
        # The search takes many small steps. A CPU is faster at those.
        self._decoder = flare.decoder.eval().requires_grad_(False)
        self._layers = {
            name: layer
            for name, layer in self._encoder.layers.named_modules()
            if isinstance(layer, nn.Linear) and ".net." not in name
        }
        self._pairs: dict[str, Pair] = {}
        for name, layer in self._layers.items():
            layer.register_forward_hook(self._learnt_part(name))
        if learnt.is_file():
            self._pairs = self._load(learnt)

    def _learnt_part(self, name: str) -> Callable[[nn.Module, tuple[Tensor], Tensor], Tensor]:
        def add(_: nn.Module, given: tuple[Tensor], out: Tensor) -> Tensor:
            pair = self._pairs.get(name)
            return out if pair is None else out + SCALE * (given[0] @ pair[0].T @ pair[1].T)

        return add

    def read(self, mouth: np.ndarray) -> list[Guess]:
        """What the clip may say, best first."""
        with torch.inference_mode():
            seen = self._encoder.look(_picture(mouth).to(self._device))
            encoded = self._encoder.think(seen).cpu()
        scores: dict[str, float] = {}
        for found in search(self._decoder, encoded):
            if text := self._words.decode(found.tokens):
                scores.setdefault(text, found.score)
        return [Guess(text, score) for text, score in scores.items()]

    def right(self, takes: Sequence[Take]) -> float:
        """The share of the words that it reads right."""
        wrong = 0
        for take in takes:
            guesses = self.read(take.mouth)
            wrong += wrong_words(take.text, guesses[0].text if guesses else "")
        return 1 - wrong / sum(len(take.text.split()) for take in takes)

    def learn(
        self,
        train: Sequence[Take],
        test: Sequence[Take],
        progress: Callable[[int, int], None] = lambda done, total: None,
        *,
        rounds: int = ROUNDS,
        seed: int = 0,
    ) -> Lesson:
        """Learn from ``train``, and keep it only when ``test`` reads at least as well as before."""
        before, old = self.right(test), self._pairs
        try:
            self._pairs = self._fresh(seed)
            self._train(train, rounds, seed, progress)
            after = self.right(test)
        except BaseException:
            self._pairs = old
            raise
        kept = after >= before
        if kept:
            self._save()
        else:
            self._pairs = old
        return Lesson(before, after, kept)

    def _fresh(self, seed: int) -> dict[str, Pair]:
        source = torch.Generator().manual_seed(seed)
        pairs = {}
        for name, layer in self._layers.items():
            a = torch.randn(RANK, layer.in_features, generator=source) / layer.in_features**0.5
            b = torch.zeros(layer.out_features, RANK)
            pairs[name] = (
                a.to(self._device).requires_grad_(),
                b.to(self._device).requires_grad_(),
            )
        return pairs

    def _train(
        self, takes: Sequence[Take], rounds: int, seed: int, progress: Callable[[int, int], None]
    ) -> None:
        random = np.random.default_rng(seed)
        values = [value for pair in self._pairs.values() for value in pair]
        optimizer = torch.optim.AdamW(values, lr=3e-4, weight_decay=0.01)
        tokens = [self._words.encode(take.text) for take in takes]
        self._decoder.to(self._device)
        try:
            for step in range(rounds * len(takes)):
                if step % len(takes) == 0:
                    order = random.permutation(len(takes))
                i = int(order[step % len(takes)])
                with torch.no_grad():
                    seen = self._encoder.look(_picture(takes[i].mouth, random).to(self._device))
                encoded = self._encoder.think(seen)
                given = torch.tensor([[EOS, *tokens[i]]], device=self._device)
                wanted = torch.tensor([*tokens[i], EOS], device=self._device)
                scores, _ = self._decoder(given, self._decoder.memory(encoded))
                loss = F.cross_entropy(scores[0], wanted, label_smoothing=0.1)
                if not torch.isfinite(loss):
                    raise RuntimeError("learning went wrong")
                optimizer.zero_grad()
                loss.backward()  # type: ignore[no-untyped-call]
                nn.utils.clip_grad_norm_(values, 5.0)
                optimizer.step()
                progress(step + 1, rounds * len(takes))
        finally:
            self._decoder.to("cpu")
        self._pairs = {name: (a.detach(), b.detach()) for name, (a, b) in self._pairs.items()}

    def _save(self) -> None:
        arrays = {}
        for name, (a, b) in self._pairs.items():
            arrays[f"{name}.a"], arrays[f"{name}.b"] = a.cpu().numpy(), b.cpu().numpy()
        self._learnt.parent.mkdir(parents=True, exist_ok=True)
        part = self._learnt.with_name("learnt.part.npz")
        np.savez(part, **arrays)  # type: ignore[arg-type]
        part.replace(self._learnt)

    def _load(self, path: Path) -> dict[str, Pair]:
        pairs = {}
        with np.load(path, allow_pickle=False) as stored:
            for name, layer in self._layers.items():
                a, b = (torch.from_numpy(stored[f"{name}.{part}"]) for part in "ab")
                if a.shape != (RANK, layer.in_features) or b.shape != (layer.out_features, RANK):
                    raise ValueError(f"{path} does not fit the model")
                pairs[name] = (a.to(self._device), b.to(self._device))
        return pairs
