import os
import subprocess
import sys
import typing
from pathlib import Path

import pytest
from typer.testing import CliRunner

import localdive
from localdive.cli import app

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib


def test_import() -> None:
    assert localdive.__version__ == "0.2.5"


def test_cli_help() -> None:
    result = CliRunner().invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "open source alternative" in result.stdout


def test_cli_version_option() -> None:
    result = CliRunner().invoke(app, ["--version"])
    assert result.exit_code == 0
    assert result.stdout.strip() == "localdive 0.2.5"


def test_every_command_has_one_line_help() -> None:
    commands = [
        (["up", "--help"], "Start the overlay"),
        (["do", "--help"], "Carry out a task"),
        (["run", "--help"], "Route a request"),
        (["point", "--help"], "Point at a screen element"),
        (["mcp", "--help"], "Run the MCP server"),
        (["setup", "--help"], "Recommend a profile"),
        (["doctor", "--help"], "Use every part of localdive"),
        (["models", "list", "--help"], "List available profiles"),
        (["models", "pull", "--help"], "Install, select and check"),
        (["config", "path", "--help"], "Print the configuration file path"),
        (["config", "show", "--help"], "Print the effective configuration"),
        (["config", "edit", "--help"], "Open the configuration file"),
        (["version", "--help"], "Print the localdive version"),
    ]
    runner = CliRunner()
    for arguments, help_text in commands:
        result = runner.invoke(app, arguments)
        assert result.exit_code == 0, arguments
        assert help_text in result.stdout, arguments


def test_dependency_markers_and_extras() -> None:
    path = Path(__file__).parents[1] / "pyproject.toml"
    project = tomllib.loads(path.read_text(encoding="utf-8"))["project"]
    dependencies = project["dependencies"]
    extras = project["optional-dependencies"]

    for dependency in dependencies:
        if dependency.startswith("pyobjc-"):
            assert "sys_platform == 'darwin'" in dependency
        if dependency.startswith("comtypes"):
            assert "sys_platform == 'win32'" in dependency
    # Newer releases have no wheel for Intel Macs, and compiling them fails without OpenSSL.
    intel = "sys_platform == 'darwin' and platform_machine == 'x86_64'"
    assert f"cryptography<49; {intel}" in dependencies
    for extra in ("voice", "ui", "macos", "windows"):
        assert set(extras[extra]) <= set(extras["all"])
    assert set(extras["voice"]) == {
        "sherpa-onnx>=2.0.4",
        "sounddevice>=0.5",
        "pyobjc-framework-AVFoundation>=10.0; sys_platform == 'darwin'",
        "soxr>=0.5; sys_platform == 'darwin'",
    }
    assert set(extras["ui"]) == {"PySide6>=6.7"}


def _subprocess_env() -> dict[str, str]:
    src_root = str(Path(localdive.__file__).resolve().parents[1])
    env = dict(os.environ)
    existing = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = f"{src_root}{os.pathsep}{existing}" if existing else src_root
    return env


def test_python_m_localdive_version_avoids_heavy_imports() -> None:
    env = _subprocess_env()
    direct = subprocess.run(
        [sys.executable, "-m", "localdive", "--version"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert direct.returncode == 0, direct.stderr
    assert direct.stdout.strip() == f"localdive {localdive.__version__}"

    heavy = (
        "numpy",
        "httpx",
        "PIL",
        "mss",
        "PySide6",
        "localdive.api",
        "localdive.providers",
        "localdive.doctor",
        "localdive.session.duplex",
    )
    for flag in ("--version", "--help"):
        probe = (
            "import json, sys; from localdive import cli; "
            f"sys.argv = ['localdive', {flag!r}];\n"
            "try:\n"
            "    cli.main()\n"
            "except SystemExit as exc:\n"
            "    assert exc.code in (0, None), exc.code\n"
            f"loaded = [m for m in {heavy!r} if m in sys.modules]\n"
            "print('LOADED:' + json.dumps(loaded))\n"
        )
        result = subprocess.run(
            [sys.executable, "-c", probe],
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
        assert result.returncode == 0, result.stderr
        marker = next(line for line in result.stdout.splitlines() if line.startswith("LOADED:"))
        assert marker == "LOADED:[]", f"{flag} eagerly imported {marker}"


@pytest.mark.parametrize(
    "module_name",
    [
        "localdive.cli",
        "localdive.api",
        "localdive.interfaces",
        "localdive.session.instance",
        "localdive.safety.killswitch",
    ],
)
def test_lightweight_imports_avoid_heavy_dependencies(module_name: str) -> None:
    heavy = ("numpy", "httpx", "PIL", "mss", "PySide6")
    probe = (
        f"import importlib, json, sys; importlib.import_module({module_name!r}); "
        f"print(json.dumps([m for m in {heavy!r} if m in sys.modules]))"
    )
    result = subprocess.run(
        [sys.executable, "-c", probe],
        capture_output=True,
        text=True,
        env=_subprocess_env(),
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "[]", f"{module_name} eagerly imported {result.stdout.strip()}"


def test_lazy_module_exports_resolve_cleanly() -> None:
    probe = (
        "import sys\n"
        "from localdive import cli, safety, session\n"
        "assert 'localdive.api' not in sys.modules\n"
        "assert cli.api.__name__ == 'localdive.api'\n"
        "for name in cli._LAZY_IMPORTS:\n"
        "    assert name in dir(cli)\n"
        "    assert getattr(cli, name) is not None\n"
        "for module in (session, safety):\n"
        "    for name in module.__all__:\n"
        "        assert name in dir(module)\n"
        "        assert getattr(module, name) is not None\n"
        "missing = '_nonexistent_lazy_export_'\n"
        "for module in (cli, session, safety):\n"
        "    try:\n"
        "        getattr(module, missing)\n"
        "    except AttributeError:\n"
        "        pass\n"
        "    else:\n"
        "        raise AssertionError(f'{module.__name__} resolved missing attribute')\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", probe],
        capture_output=True,
        text=True,
        env=_subprocess_env(),
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_api_annotations_still_resolve_after_lazy_imports() -> None:
    from localdive import api

    runtime_hints = typing.get_type_hints(api.Runtime.__init__)
    assert {"screen", "actuator", "brain", "elements", "windows"} <= runtime_hints.keys()
    assert typing.get_type_hints(api.attach_overlay)["overlay"] is not None
    assert typing.get_type_hints(api.attach_voice)["tts"] is not None
