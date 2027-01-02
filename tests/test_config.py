from pathlib import Path
from typing import Any

import pytest
import tomli_w
import tomllib

from localdive import config as config_module
from localdive.config import (
    find_model,
    load_config,
    profile_config,
    resolve_decider,
    resolve_model,
    save_config,
)


def old_file(path: Path, **changes: dict[str, Any]) -> Path:
    """A file as localdive 0.1.0 saved it: every value written out, decider included."""
    config = profile_config("balanced")
    config["decider"] = {"runtime": "ollama", "model": "qwen3.5:4b"}
    for section, values in changes.items():
        config[section].update(values)
    path.write_text(tomli_w.dumps(config), encoding="utf-8")
    return path


def test_the_decider_follows_the_brain_to_another_runtime(tmp_path: Path) -> None:
    brain = {"runtime": "lmstudio", "model": "my-model", "base_url": "http://127.0.0.1:4321/v1"}

    config = load_config(old_file(tmp_path / "config.toml", brain=brain))

    decider = resolve_decider(config)
    assert decider["runtime"] == "lmstudio"
    assert decider["model"] == "my-model"
    assert decider["base_url"] == "http://127.0.0.1:4321/v1"


def test_a_decider_chosen_by_the_user_stays(tmp_path: Path) -> None:
    path = old_file(tmp_path / "config.toml", decider={"model": "mertkayacs/deem-4b"})
    assert resolve_decider(load_config(path))["model"] == "mertkayacs/deem-4b"

    on_lmstudio = {"brain": {"runtime": "lmstudio", "model": "m"}, "decider": "deem-4b"}
    assert resolve_decider(on_lmstudio) == {
        "runtime": "lmstudio",
        "model": "deem-4b",
        "calibration": "builtin:deem-4b",
        "prompt": "jev",
    }


def test_a_dict_decider_keeps_its_catalog_defaults() -> None:
    decider = resolve_decider({"decider": {"model": "mertkayacs/deem-4b", "prompt": "chat"}})

    assert decider == {
        "runtime": "ollama",
        "model": "mertkayacs/deem-4b",
        "calibration": "builtin:deem-4b",
        "prompt": "chat",
    }


def test_only_a_decider_table_sets_the_language() -> None:
    table = resolve_decider({"decider": {"model": "mertkayacs/karar-4b", "language": "tr"}})

    assert table["language"] == "tr"
    assert table["calibration"] == "builtin:karar-4b"
    by_name = resolve_decider({"language": "tr", "decider": "karar-4b"})
    assert "language" not in by_name


def test_a_new_catalog_default_reaches_users_who_never_changed_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    unchanged = old_file(tmp_path / "unchanged.toml", brain={"timeout": 12})
    chosen = old_file(tmp_path / "chosen.toml", brain={"model": "other:7b"})
    catalog = config_module.available_profiles()
    catalog["balanced"]["brain"].update(model="new:4b", replaces=["qwen3.5:4b"])
    monkeypatch.setattr(config_module, "_profile_data", lambda: catalog)

    config = load_config(unchanged)
    assert config["brain"]["model"] == "new:4b"
    assert config["brain"]["timeout"] == 12
    assert resolve_decider(config)["model"] == "new:4b"
    assert load_config(chosen)["brain"]["model"] == "other:7b"


def test_saving_keeps_only_what_differs_from_the_profile(tmp_path: Path) -> None:
    config = profile_config("tiny")
    config["max_side"] = 640
    config["eyes"]["model"] = "my-eyes"

    path = save_config(config, tmp_path / "config.toml")

    with path.open("rb") as handle:
        stored = tomllib.load(handle)
    assert stored == {"profile": "tiny", "max_side": 640, "eyes": {"model": "my-eyes"}}
    assert load_config(path) == config


def test_saving_never_stores_a_literal_api_key(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = profile_config("tiny")
    config["brain"]["api_key"] = "sk-super-secret"
    config["brain"]["api_key_env"] = "TEST_KEY_VAR"

    path = save_config(config, tmp_path / "config.toml")

    with path.open("rb") as handle:
        stored = tomllib.load(handle)
    assert "api_key" not in stored.get("brain", {})
    assert stored["brain"]["api_key_env"] == "TEST_KEY_VAR"
    assert "sk-super-secret" not in path.read_text(encoding="utf-8")
    assert "api_key_env" in capsys.readouterr().err


def test_roles_with_the_same_model_share_the_context() -> None:
    config = profile_config("balanced")
    assert resolve_model(config, "brain")["context"] == 8192
    assert resolve_model(config, "decider")["context"] == 8192
    assert resolve_model(config, "eyes")["context"] == 4096

    config["eyes"] = {"runtime": "ollama", "model": "qwen3.5:4b", "adapter": "generic-json"}
    assert resolve_model(config, "eyes")["context"] == 8192
    config["brain"]["context"] = 16384
    assert {resolve_model(config, role)["context"] for role in ("brain", "eyes", "decider")} == {
        16384
    }


@pytest.mark.parametrize(
    ("tag", "installed", "found"),
    [
        ("mertkayacs/deixis-4b:q4_k_m", "deixis-4b", "deixis-4b"),
        ("qwen3.5:2b", "/models/Qwen3.5-2B-Q4_K_M.gguf", "/models/Qwen3.5-2B-Q4_K_M.gguf"),
        ("qwen3.5:2b", "mlx-community/Qwen3.5-2B-4bit", "mlx-community/Qwen3.5-2B-4bit"),
        ("mertkayacs/deem-4b", "mertkayacs/deem-4b:latest", "mertkayacs/deem-4b"),
        ("qwen3.5:2b", "qwen3.5-27b", None),
    ],
)
def test_models_are_found_under_the_names_of_each_runtime(
    tag: str, installed: str, found: str | None
) -> None:
    assert find_model(tag, ["something-else", installed]) == found


def test_a_profile_on_another_runtime_uses_the_models_installed_there() -> None:
    config = profile_config("tiny", "lmstudio", ["deixis-0.8b", "qwen3.5-2b"])

    assert config["brain"]["model"] == "qwen3.5-2b"
    assert config["eyes"]["model"] == "deixis-0.8b"
    assert config["eyes"]["adapter"] == "deixis"
    assert resolve_decider(config)["runtime"] == "lmstudio"


def test_a_server_with_one_model_serves_every_role() -> None:
    config = profile_config("balanced", "llama.cpp", ["/models/Holo-7B-Q4_K_M.gguf"])

    assert config["brain"]["model"] == config["eyes"]["model"] == "/models/Holo-7B-Q4_K_M.gguf"
    assert config["eyes"]["adapter"] == "holo"


def test_hermes_decides_with_a_model_that_can(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text(
        'profile = "hermes"\n[decider]\nruntime = "ollama"\nmodel = "hermes3:8b"\n',
        encoding="utf-8",
    )

    assert resolve_decider(load_config(path))["model"] == "qwen3.5:4b"

    installed = ["hermes-3-llama-3.1-8b", "qwen3.5-4b", "deixis-4b"]
    there = resolve_decider(profile_config("hermes", "lmstudio", installed))
    assert (there["runtime"], there["model"]) == ("lmstudio", "qwen3.5-4b")
    missing = resolve_decider(profile_config("hermes", "lmstudio", ["hermes3-8b", "deixis-4b"]))
    assert missing["model"] == "hermes3-8b"


def test_audio_config_defaults_round_trip_and_clamping(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    cfg = profile_config("balanced")
    assert cfg["listen"]["input_device"] == ""
    assert cfg["listen"]["agc"] is False
    assert cfg["listen"]["input_gain_db"] == 0.0
    assert cfg["listen"]["vad_threshold"] == 0.5
    assert cfg["listen"]["echo_cancellation"] is True
    assert cfg["reply"]["output_device"] == ""

    cfg["listen"]["input_device"] = "USB Mic"
    cfg["listen"]["agc"] = True
    cfg["listen"]["input_gain_db"] = 9.5
    cfg["listen"]["vad_threshold"] = 0.35
    cfg["listen"]["echo_cancellation"] = False
    cfg["reply"]["output_device"] = 0
    save_config(cfg, path)

    loaded = load_config(path)
    assert loaded["listen"]["input_device"] == "USB Mic"
    assert loaded["listen"]["agc"] is True
    assert loaded["listen"]["input_gain_db"] == pytest.approx(9.5)
    assert loaded["listen"]["vad_threshold"] == pytest.approx(0.35)
    assert loaded["listen"]["echo_cancellation"] is False
    assert loaded["reply"]["output_device"] == 0

    clamped_path = tmp_path / "clamped.toml"
    clamped_path.write_text(
        "[listen]\ninput_gain_db = 48.0\nvad_threshold = 0.01\n",
        encoding="utf-8",
    )
    clamped = load_config(clamped_path)
    assert clamped["listen"]["input_gain_db"] == 24.0
    assert clamped["listen"]["vad_threshold"] == 0.05

    low_path = tmp_path / "clamped_low.toml"
    low_path.write_text(
        "[listen]\ninput_gain_db = -50.0\nvad_threshold = 1.8\n",
        encoding="utf-8",
    )
    low = load_config(low_path)
    assert low["listen"]["input_gain_db"] == -12.0
    assert low["listen"]["vad_threshold"] == 0.95

    none_cfg = profile_config("tiny")
    none_cfg["listen"]["input_device"] = None
    none_cfg["reply"]["output_device"] = None
    none_path = save_config(none_cfg, tmp_path / "none_devices.toml")
    assert load_config(none_path)["listen"]["input_device"] == ""
    assert load_config(none_path)["reply"]["output_device"] == ""


def test_local_decider_matching_profile_default_stays_local_when_brain_is_hosted(
    tmp_path: Path,
) -> None:
    path = tmp_path / "config.toml"
    path.write_text(
        'profile = "balanced"\n\n'
        "[brain]\n"
        'runtime = "openai"\n'
        'base_url = "https://openrouter.ai/api/v1"\n'
        'api_key_env = "OPENROUTER_API_KEY"\n'
        'model = "qwen/qwen2.5-vl-72b-instruct"\n\n'
        "[decider]\n"
        'runtime = "ollama"\n'
        'model = "qwen3.5:4b"\n',
        encoding="utf-8",
    )

    loaded = load_config(path)
    decider = resolve_decider(loaded)

    assert decider["runtime"] == "ollama"
    assert decider["model"] == "qwen3.5:4b"
    assert "base_url" not in decider
    assert "api_key_env" not in decider

    # Also verify a hosted preset preserves an explicit local decider.
    hosted_path = tmp_path / "hosted.toml"
    hosted_path.write_text(
        'profile = "balanced"\n'
        'hosted = "ollama"\n'
        "hosted_consent = true\n\n"
        "[brain]\n"
        'runtime = "openai"\n'
        'base_url = "https://ollama.com/v1"\n'
        'api_key_env = "OLLAMA_API_KEY"\n'
        'model = "gemma4:31b"\n\n'
        "[decider]\n"
        'runtime = "ollama"\n'
        'model = "qwen3.5:4b"\n',
        encoding="utf-8",
    )
    hosted_decider = resolve_decider(load_config(hosted_path))
    assert hosted_decider["runtime"] == "ollama"
    assert hosted_decider["model"] == "qwen3.5:4b"
    assert "base_url" not in hosted_decider


def test_favorite_models_normalize_and_round_trip(tmp_path: Path) -> None:
    from localdive.config import normalize_favorite_models

    assert normalize_favorite_models("qwen3.5:4b") == []
    assert normalize_favorite_models(["  gemma4:12b ", "", "GEMMA4:12B", 42, "llava:13b"]) == [
        "gemma4:12b",
        "llava:13b",
    ]

    # Empty favorites stay omitted from config.toml.
    empty_path = tmp_path / "empty.toml"
    cfg = profile_config("balanced")
    save_config(cfg, empty_path)
    assert "favorite_models" not in empty_path.read_text(encoding="utf-8")
    assert load_config(empty_path)["favorite_models"] == []

    # Non-empty favorites persist in user order and normalize on load.
    fav_path = tmp_path / "fav.toml"
    cfg["favorite_models"] = [" gemma4:12b ", "qwen2.5vl:7b", "gemma4:12b"]
    save_config(cfg, fav_path)
    reloaded = load_config(fav_path)
    assert reloaded["favorite_models"] == ["gemma4:12b", "qwen2.5vl:7b"]


@pytest.mark.parametrize(
    "base_url",
    [
        "http://127.0.0.2:4321/v1",
        "http://127.5.0.9:4321/v1",
        "http://[0:0:0:0:0:0:0:1]:4321/v1",
        "http://localhost.:4321/v1",
        "http://api.localhost:4321/v1",
        "http://[::ffff:127.0.0.1]:4321/v1",
        "http://[::ffff:7f00:1]:4321/v1",
        "http://127.1:4321/v1",
        "http://0x7f000001:4321/v1",
        "http://2130706433:4321/v1",
    ],
)
def test_a_brain_on_any_loopback_address_is_local(
    tmp_path: Path, base_url: str
) -> None:
    brain = {"runtime": "lmstudio", "model": "my-model", "base_url": base_url}

    config = load_config(old_file(tmp_path / "config.toml", brain=brain))

    decider = resolve_decider(config)
    assert decider["runtime"] == "lmstudio"
    assert decider["model"] == "my-model"
    assert decider["base_url"] == base_url
