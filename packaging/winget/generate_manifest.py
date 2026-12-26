"""Generate a draft winget manifest from a built release installer."""

import argparse
import hashlib
import json
from pathlib import Path

import tomllib


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installer", type=Path)
    parser.add_argument("url")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[2]

    with (root / "pyproject.toml").open("rb") as file:
        version = tomllib.load(file)["project"]["version"]

    expected_name = f"localdive-{version}-setup.exe"

    if args.installer.name != expected_name:
        parser.error(f"Expected installer named {expected_name}")

    checksum = hashlib.sha256(args.installer.read_bytes()).hexdigest().upper()

    manifest = {
        "PackageIdentifier": "EschatiaLabs.LocalDive",
        "PackageVersion": version,
        "PackageLocale": "en-US",
        "Publisher": "EschatiaLabs",
        "PackageName": "localdive",
        "PackageUrl": "https://localdive.info",
        "License": "Apache-2.0",
        "ShortDescription": "Fully local open source AI computer-use assistant",
        "InstallerType": "inno",
        "Scope": "user",
        "Commands": ["localdive"],
        "Dependencies": {"PackageDependencies": [{"PackageIdentifier": "astral-sh.uv"}]},
        "Installers": [
            {
                "Architecture": "x86",
                "InstallerUrl": args.url,
                "InstallerSha256": checksum,
            }
        ],
        "ManifestType": "singleton",
        "ManifestVersion": "1.6.0",
    }

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(manifest, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
