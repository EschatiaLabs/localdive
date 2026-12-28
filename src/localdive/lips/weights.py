"""Gets the weights of FLARE: only the third of the published checkpoint that is needed.

The authors publish a 4.8 GB training checkpoint, a zip of uncompressed entries. This asks the
server for 1.6 GB of it and writes them as half-precision safetensors (0.8 GB). The checkpoint is a
pickle. It is read with a list of allowed names, so nothing in it can run.
"""

from __future__ import annotations

import io
import json
import pickle
import struct
import time
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any

import httpx
import numpy as np

from localdive.voice.models import sha256_file

URL = (
    "https://huggingface.co/Anony94/FLARE-checkpoints/resolve/"
    "6187ad650dc1786a8efc8b6bfbee37bbf62c4b2e/exp_22_2_large/finetuned/checkpoints/"
    "checkpoint_last.pt"
)
SIZE = 4_847_720_701
SHA256 = "ebc080e5ed8530ba4b52c54001f1352ca53f587e4b29f4adcfc875631dc21e48"
"""Of the finished file."""

_PREFIXES = {
    "encoder.w2v_model.feature_extractor_video_face.": "encoder.face.",
    "encoder.w2v_model.feature_extractor_video_lip.": "encoder.lip.",
    "encoder.w2v_model.layer_norm.": "encoder.layer_norm.",
    "encoder.w2v_model.post_extract_proj.": "encoder.post_extract_proj.",
    "encoder.w2v_model.encoder.layers.": "encoder.layers.",
    "decoder.embed_tokens.": "decoder.embed_tokens.",
    "decoder.layers.": "decoder.layers.",
    "decoder.layer_norm.": "decoder.layer_norm.",
}
_MOST = 32 << 20
_GAP = 1 << 16

Fetch = Callable[[int, int], bytes]
"""The bytes of the checkpoint from the first place up to the second."""


class WeightsError(RuntimeError):
    """The weights could not be fetched or are not what they should be."""


def from_web(client: httpx.Client, url: str = URL) -> Fetch:
    def fetch(start: int, end: int) -> bytes:
        for attempt in range(5):
            try:
                answer = client.get(url, headers={"Range": f"bytes={start}-{end - 1}"})
            except httpx.TransportError as error:
                if attempt == 4:
                    raise WeightsError(f"the connection failed: {error}") from error
            else:
                if answer.status_code == 206 and len(answer.content) == end - start:
                    return answer.content
                if answer.status_code < 500 or attempt == 4:
                    raise WeightsError(f"the download server answered {answer.status_code}")
            time.sleep(2**attempt)
        raise AssertionError("not reached")

    return fetch


class _Far(io.RawIOBase):
    """A file somewhere else, for zipfile."""

    def __init__(self, fetch: Fetch, size: int) -> None:
        self._fetch, self._size, self._at = fetch, size, 0

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self._at

    def seek(self, offset: int, whence: int = 0) -> int:
        self._at = offset + (0, self._at, self._size)[whence]
        return self._at

    def readinto(self, buffer: Any) -> int:
        end = min(self._at + len(buffer), self._size)
        if end <= self._at:
            return 0
        data = self._fetch(self._at, end)
        buffer[: len(data)] = data
        self._at = end
        return len(data)


@dataclass(frozen=True)
class _Tensor:
    key: str
    kind: str
    offset: int
    shape: tuple[int, ...]


class _Nothing:
    """In place of everything else in the checkpoint. It keeps nothing and does nothing."""

    def __init__(self, *args: Any, **kwargs: Any) -> None: ...
    def __call__(self, *args: Any, **kwargs: Any) -> _Nothing:
        return self

    def __setstate__(self, state: Any) -> None: ...
    def __setitem__(self, key: Any, value: Any) -> None: ...
    def append(self, value: Any) -> None: ...
    def extend(self, values: Any) -> None: ...


class _Pickle(pickle.Unpickler):
    def find_class(self, module: str, name: str) -> Any:
        if (module, name) == ("collections", "OrderedDict"):
            return dict
        if (module, name) == ("torch._utils", "_rebuild_tensor_v2"):
            return self._tensor
        if (module, name) == ("torch._utils", "_rebuild_parameter"):
            return lambda tensor, *_: tensor
        if module == "torch" and name.endswith("Storage"):
            return name
        return _Nothing

    def persistent_load(self, pid: Any) -> Any:
        return pid[1], pid[2]

    @staticmethod
    def _tensor(storage: Any, offset: int, shape: Any, *_: Any) -> _Tensor:
        return _Tensor(str(storage[1]), str(storage[0]), offset, tuple(shape))


@dataclass(frozen=True)
class Wanted:
    name: str
    shape: tuple[int, ...]
    is_float: bool
    start: int
    end: int


def plan(fetch: Fetch, size: int = SIZE) -> list[Wanted]:
    """Which bytes to copy, in the order of the checkpoint."""
    try:
        archive = zipfile.ZipFile(io.BufferedReader(_Far(fetch, size), 1 << 19))
        entries = {entry.filename: entry for entry in archive.infolist()}
        main = next(name for name in entries if name.endswith("/data.pkl"))
        model = _Pickle(io.BytesIO(archive.read(main))).load()["model"]
    except (zipfile.BadZipFile, pickle.UnpicklingError, StopIteration, KeyError) as error:
        raise WeightsError("the checkpoint is not as expected") from error
    folder = main.removesuffix("data.pkl") + "data/"
    wanted = []
    for key, tensor in model.items():
        prefix = next((old for old in _PREFIXES if key.startswith(old)), None)
        if prefix is None or not isinstance(tensor, _Tensor):
            continue
        width = {"FloatStorage": 4, "LongStorage": 8}.get(tensor.kind)
        entry = entries.get(folder + tensor.key)
        if width is None or entry is None or entry.compress_type != zipfile.ZIP_STORED:
            raise WeightsError(f"{key} is not as expected")
        # torch fills the local header, so that every entry starts at a multiple of 64. The padding
        # is an extra field, whose own four bytes come first.
        header = entry.header_offset + 30 + len(entry.filename.encode())
        begin = (header + 4 + 63) // 64 * 64 + tensor.offset * width
        end = begin + int(np.prod(tensor.shape, dtype=np.int64)) * width
        name = _PREFIXES[prefix] + key.removeprefix(prefix)
        wanted.append(Wanted(name, tensor.shape, width == 4, begin, end))
    if not wanted:
        raise WeightsError("the checkpoint has no FLARE weights")
    return sorted(wanted, key=lambda tensor: tensor.start)


def _layout(wanted: list[Wanted]) -> tuple[bytes, dict[str, int], int]:
    """The header of the finished file, where each tensor starts in it, and its size."""
    entries: dict[str, Any] = {}
    places: dict[str, int] = {}
    at = 0
    for tensor in sorted(wanted, key=lambda tensor: tensor.name):
        size = (tensor.end - tensor.start) // (2 if tensor.is_float else 1)
        entries[tensor.name] = {
            "dtype": "F16" if tensor.is_float else "I64",
            "shape": list(tensor.shape),
            "data_offsets": [at, at + size],
        }
        places[tensor.name] = at
        at += size
    text = json.dumps(entries, separators=(",", ":")).encode()
    text += b" " * (-(len(text) + 8) % 64)
    header = struct.pack("<Q", len(text)) + text
    return header, {k: v + len(header) for k, v in places.items()}, at + len(header)


def _runs(wanted: list[Wanted]) -> list[list[Wanted]]:
    """Neighbours are fetched together."""
    runs: list[list[Wanted]] = []
    for tensor in wanted:
        if (
            runs
            and 0 <= tensor.start - runs[-1][-1].end <= _GAP
            and tensor.end - runs[-1][0].start <= _MOST
        ):
            runs[-1].append(tensor)
        else:
            runs.append([tensor])
    return runs


def download(
    path: Path,
    progress: Callable[[int, int], None] = lambda done, total: None,
    *,
    fetch: Fetch | None = None,
    size: int = SIZE,
    sha256: str = SHA256,
) -> None:
    """Fetch what is missing. Stopped half way, it goes on from there the next time."""
    if fetch is None:
        with httpx.Client(
            follow_redirects=True, timeout=60, headers={"User-Agent": "localdive-models"}
        ) as client:
            return download(path, progress, fetch=from_web(client), size=size, sha256=sha256)
    wanted = plan(fetch, size)
    header, places, whole = _layout(wanted)
    runs = _runs(wanted)
    path.parent.mkdir(parents=True, exist_ok=True)
    part, journal = path.with_name(path.name + ".part"), path.with_name(path.name + ".done")
    ready = 0
    if part.is_file() and part.stat().st_size == whole and journal.is_file():
        ready = int(journal.read_text() or 0)
    if not ready:
        with part.open("wb") as new:
            new.write(header)
            new.truncate(whole)
    total = sum(run[-1].end - run[0].start for run in runs)
    done = sum(run[-1].end - run[0].start for run in runs[:ready])
    progress(done, total)
    with part.open("r+b") as file:
        for number, run in enumerate(runs[ready:], ready + 1):
            first = run[0].start
            data = fetch(first, run[-1].end)
            for tensor in run:
                piece = data[tensor.start - first : tensor.end - first]
                file.seek(places[tensor.name])
                file.write(
                    np.frombuffer(piece, "<f4").astype("<f2").tobytes()
                    if tensor.is_float
                    else piece
                )
            file.flush()
            journal.write_text(str(number))
            done += len(data)
            progress(done, total)
    if sha256_file(part) != sha256:
        part.unlink()
        journal.unlink(missing_ok=True)
        raise WeightsError("the download does not match its checksum. Try again")
    part.replace(path)
    journal.unlink(missing_ok=True)


def load(path: Path) -> dict[str, np.ndarray]:
    """The tensors of the finished file. They stay on the disk until they are used."""
    with path.open("rb") as file:
        length = _length(file)
        header = json.loads(file.read(length))
    kinds = {"F16": "<f2", "I64": "<i8"}
    data = np.memmap(path, mode="r", offset=8 + length)
    tensors = {}
    for name, entry in header.items():
        start, end = entry["data_offsets"]
        tensors[name] = data[start:end].view(kinds[entry["dtype"]]).reshape(entry["shape"])
    return tensors


def _length(file: IO[bytes]) -> int:
    (length,) = struct.unpack("<Q", file.read(8))
    return int(length)
