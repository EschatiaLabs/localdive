"""Offline speech synthesis through sherpa-onnx."""

from __future__ import annotations

import threading
from collections.abc import Iterable
from pathlib import Path

import httpx
import numpy as np
import sherpa_onnx

from localdive.voice.audio import AudioPlayer
from localdive.voice.models import (
    DEFAULT_TTS,
    DEFAULT_TTS_ZH,
    ModelInfo,
    Progress,
    ensure_models,
    get,
)

KOKORO_V0_19_VOICES = (
    "af",
    "af_bella",
    "af_nicole",
    "af_sarah",
    "af_sky",
    "am_adam",
    "am_michael",
    "bf_emma",
    "bf_isabella",
    "bm_george",
    "bm_lewis",
)
"""Speaker ids of the Kokoro v0.19 voices.bin file, in file order."""

KOKORO_V1_0_VOICES = (
    "af_alloy",
    "af_aoede",
    "af_bella",
    "af_heart",
    "af_jessica",
    "af_kore",
    "af_nicole",
    "af_nova",
    "af_river",
    "af_sarah",
    "af_sky",
    "am_adam",
    "am_echo",
    "am_eric",
    "am_fenrir",
    "am_liam",
    "am_michael",
    "am_onyx",
    "am_puck",
    "am_santa",
    "bf_alice",
    "bf_emma",
    "bf_isabella",
    "bf_lily",
    "bm_daniel",
    "bm_fable",
    "bm_george",
    "bm_lewis",
    "ef_dora",
    "em_alex",
    "ff_siwis",
    "hf_alpha",
    "hf_beta",
    "hm_omega",
    "hm_psi",
    "if_sara",
    "im_nicola",
    "jf_alpha",
    "jf_gongitsune",
    "jf_nezumi",
    "jf_tebukuro",
    "jm_kumo",
    "pf_dora",
    "pm_alex",
    "pm_santa",
    "zf_xiaobei",
    "zf_xiaoni",
    "zf_xiaoxiao",
    "zf_xiaoyi",
    "zm_yunjian",
    "zm_yunxi",
    "zm_yunxia",
    "zm_yunyang",
    "em_santa",
)
"""Speaker ids of the Kokoro multi-lang v1.0 voices.bin file, in file order."""

DEFAULT_KOKORO_ZH_VOICE = "zf_xiaoxiao"
"""Default Mandarin speaker for the Chinese Kokoro voice when none is configured."""

SUPERTONIC_VOICES = ("F1", "F2", "F3", "F4", "F5", "M1", "M2", "M3", "M4", "M5")
"""Speaker ids of the Supertonic voice.bin file, sorted by style JSON name."""

SUPERTONIC_STEPS = 5
"""Default diffusion steps for Supertonic synthesis."""

_STOP, _CONTINUE = 0, 1
"""What the generate() callback of sherpa-onnx 2.x returns."""


class TTSError(RuntimeError):
    """A synthesizer could not be built or speaking failed."""


def _pick(model_dir: Path, pattern: str) -> Path:
    matches = sorted(p for p in model_dir.glob(pattern) if p.is_file())
    if not matches:
        raise TTSError(f"{model_dir}: no file matches {pattern}")
    quantized = [p for p in matches if ".int8." in p.name]
    return (quantized or matches)[0]


def _joined_paths(paths: Path | tuple[Path, ...] | None) -> str:
    """Format one or more existing paths as the comma-separated list sherpa-onnx expects."""
    if paths is None:
        return ""
    items = (paths,) if isinstance(paths, Path) else paths
    return ",".join(str(p) for p in items if p.exists())


def voice_sid(
    model_dir: Path,
    engine: str,
    voice: str | None,
    default: int,
    *,
    voice_names: tuple[str, ...] | None = None,
) -> int:
    """Translate a voice name into the speaker id sherpa-onnx expects."""
    if voice is None:
        return default
    if voice_names is not None and voice in voice_names:
        return voice_names.index(voice)
    if engine == "kokoro" and voice in KOKORO_V0_19_VOICES:
        return KOKORO_V0_19_VOICES.index(voice)
    if engine == "supertonic" and voice.upper() in SUPERTONIC_VOICES:
        return SUPERTONIC_VOICES.index(voice.upper())
    names = sorted(p.stem for p in (model_dir / "voices").glob("*.bin"))
    if voice in names:
        return names.index(voice)
    raise TTSError(f"unknown voice {voice!r} for the {engine} model")


def build_tts(
    info: ModelInfo,
    model_dir: Path,
    *,
    lexicon: Path | tuple[Path, ...] | None = None,
    text_normalisation: Path | tuple[Path, ...] | None = None,
    num_threads: int = 1,
) -> object:
    """Create the sherpa-onnx synthesizer for a registry entry."""
    if info.engine == "kokoro":
        tokens = _pick(model_dir, "tokens.txt")
        voices = model_dir / "voices.bin"
        if not voices.is_file():
            voices = model_dir / "voices"
        model_config = sherpa_onnx.OfflineTtsModelConfig(
            kokoro=sherpa_onnx.OfflineTtsKokoroModelConfig(
                model=str(_pick(model_dir, "model*.onnx")),
                voices=str(voices),
                tokens=str(tokens),
                lexicon=_joined_paths(lexicon),
            ),
            num_threads=num_threads,
            provider="cpu",
            debug=False,
        )
    elif info.engine == "vits":
        tokens = _pick(model_dir, "tokens.txt")
        model_config = sherpa_onnx.OfflineTtsModelConfig(
            vits=sherpa_onnx.OfflineTtsVitsModelConfig(
                model=str(_pick(model_dir, "*.onnx")),
                tokens=str(tokens),
                lexicon=_joined_paths(lexicon),
            ),
            num_threads=num_threads,
            provider="cpu",
            debug=False,
        )
    elif info.engine == "supertonic":
        supertonic_cls = getattr(sherpa_onnx, "OfflineTtsSupertonicModelConfig", None)
        if supertonic_cls is None:
            raise TTSError(
                f"{info.key} needs sherpa-onnx 2.0 or newer, run pip install -U sherpa-onnx"
            )
        model_config = sherpa_onnx.OfflineTtsModelConfig(
            supertonic=supertonic_cls(
                duration_predictor=str(_pick(model_dir, "duration_predictor*.onnx")),
                text_encoder=str(_pick(model_dir, "text_encoder*.onnx")),
                vector_estimator=str(_pick(model_dir, "vector_estimator*.onnx")),
                vocoder=str(_pick(model_dir, "vocoder*.onnx")),
                tts_json=str(_pick(model_dir, "tts.json")),
                unicode_indexer=str(_pick(model_dir, "unicode_indexer.bin")),
                voice_style=str(_pick(model_dir, "voice.bin")),
            ),
            num_threads=num_threads,
            provider="cpu",
            debug=False,
        )
    else:
        raise TTSError(f"{info.key}: unknown TTS engine {info.engine!r}")

    config = sherpa_onnx.OfflineTtsConfig(
        model=model_config,
        rule_fsts=_joined_paths(text_normalisation),
    )
    if not config.validate():
        raise TTSError(f"{info.key}: sherpa-onnx rejected the TTS configuration")
    try:
        return sherpa_onnx.OfflineTts(config)
    except Exception as exc:
        raise TTSError(f"cannot load the TTS model {info.key}: {exc}") from exc


class Speaker:
    """Implements the TTS protocol on top of a player. A subclass turns one sentence into audio.

    Synthesis runs on a worker thread, so a sentence starts to play before it is finished and the
    next one is prepared meanwhile. ``stop`` silences the voice at once, the rest of the synthesis
    ends in the background.
    """

    def __init__(self, player: AudioPlayer) -> None:
        self._player = player
        self._stop = threading.Event()
        self._worker: threading.Thread | None = None
        self._error: BaseException | None = None

    def _synthesize(self, sentence: str) -> None:
        """Hand the audio of one sentence to the player. Return early once _stop is set."""
        raise NotImplementedError

    def speak(self, text: str | Iterable[str]) -> None:
        """Block until everything has played or stop() was called.

        An iterator of sentences can be given while they are still being written.
        """
        sentences = [text] if isinstance(text, str) else text
        if self._worker is not None:
            self._worker.join()
        self._stop.clear()
        self._error = None
        self._player.begin()
        self._worker = threading.Thread(
            target=self._work, args=(sentences,), name="localdive-tts", daemon=True
        )
        self._worker.start()
        self._player.drain()
        if self._error is not None:
            raise TTSError(f"speech synthesis failed: {self._error}") from self._error

    def _work(self, sentences: Iterable[str]) -> None:
        try:
            for sentence in sentences:
                if self._stop.is_set():
                    break
                if sentence.strip():
                    self._synthesize(sentence.strip())
        except Exception as exc:
            # speak() raises it on the caller's thread.
            self._error = exc
        finally:
            self._player.end()

    def stop(self) -> None:
        """Silence the voice. Safe from any thread."""
        self._stop.set()
        self._player.stop()


class SherpaTTS(Speaker):
    """Speaks with a sherpa-onnx model."""

    def __init__(
        self,
        tts: object,
        *,
        player: AudioPlayer,
        sid: int = 0,
        speed: float = 1.0,
        language: str = "",
        num_steps: int | None = None,
    ) -> None:
        super().__init__(player)
        self._tts = tts
        self.sid = sid
        self.speed = speed
        self.language = language
        self.num_steps = num_steps

    @property
    def sample_rate(self) -> int:
        return int(self._tts.sample_rate)  # type: ignore[attr-defined]

    def _synthesize(self, sentence: str) -> None:
        if self.num_steps is not None:
            gen = sherpa_onnx.GenerationConfig()
            gen.sid = self.sid
            gen.speed = self.speed
            gen.num_steps = self.num_steps
            if self.language:
                gen.extra = {"lang": self.language}
            self._tts.generate(  # type: ignore[attr-defined]
                sentence, gen, callback=self._on_chunk
            )
            return
        self._tts.generate(  # type: ignore[attr-defined]
            sentence, sid=self.sid, speed=self.speed, callback=self._on_chunk
        )

    def _on_chunk(self, samples: np.ndarray, progress: float) -> int:
        if self._stop.is_set():
            return _STOP
        # The array belongs to sherpa-onnx and changes after the callback.
        self._player.enqueue(np.array(samples, dtype=np.float32), self.sample_rate)
        return _CONTINUE


def load_tts(
    key: str = DEFAULT_TTS,
    *,
    voice: str | None = None,
    sid: int = 0,
    speed: float = 1.0,
    language: str = "",
    cache: Path | None = None,
    player: AudioPlayer | None = None,
    num_threads: int = 1,
    progress: Progress | None = None,
    client: httpx.Client | None = None,
) -> SherpaTTS:
    """Download (when needed), load and return a synthesizer from the registry."""
    info = get(key)
    if info.kind != "tts":
        raise TTSError(f"{key} is a {info.kind} model, expected tts")
    paths = ensure_models([key], cache=cache, progress=progress, client=client)
    model_dir = paths[key]
    is_zh_kokoro = info.key == DEFAULT_TTS_ZH
    lexicon: Path | tuple[Path, ...] | None
    text_norm: Path | tuple[Path, ...] | None
    if is_zh_kokoro:
        # Multi-lang v1.0 bundles its own Chinese/English lexicons and rule FSTs in the archive.
        lexicon = (model_dir / "lexicon-us-en.txt", model_dir / "lexicon-zh.txt")
        text_norm = (model_dir / "date-zh.fst", model_dir / "number-zh.fst")
    else:
        lexicon = paths.get("lexicon-en-us")
        tn_dir = paths.get("tn-en")
        text_norm = tn_dir / "english_tn.fst" if tn_dir is not None else None
    tts = build_tts(
        info,
        model_dir,
        lexicon=lexicon,
        text_normalisation=text_norm,
        num_threads=num_threads,
    )
    lang = ""
    num_steps: int | None = None
    if info.engine == "supertonic":
        supported = set(info.languages.split())
        lang = language if language in supported else "en"
        num_steps = SUPERTONIC_STEPS
    default_sid = sid
    voice_names: tuple[str, ...] | None = None
    if is_zh_kokoro:
        voice_names = KOKORO_V1_0_VOICES
        if voice is None and sid == 0:
            default_sid = KOKORO_V1_0_VOICES.index(DEFAULT_KOKORO_ZH_VOICE)
    return SherpaTTS(
        tts,
        player=player if player is not None else AudioPlayer(),
        sid=voice_sid(model_dir, info.engine, voice, default_sid, voice_names=voice_names),
        speed=speed,
        language=lang,
        num_steps=num_steps,
    )


def make_tts(
    settings: dict[str, object],
    *,
    key: str = DEFAULT_TTS,
    voice: str | None = None,
    language: str = "",
    player: AudioPlayer | None = None,
    num_threads: int = 1,
) -> Speaker:
    """Select the configured TTS engine, keeping sherpa-onnx as the default."""
    if settings.get("engine") == "voxcpm":
        from localdive.voice.voxcpm import VoxCPMTTS

        return VoxCPMTTS.from_settings(settings, player=player)
    if language:
        return load_tts(key, voice=voice, language=language, player=player, num_threads=num_threads)
    return load_tts(key, voice=voice, player=player, num_threads=num_threads)
