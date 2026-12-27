"""Build a relocatable offline CPU module outside the API environment (Windows x64)."""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import platform
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

SPEC = (
    Path(__file__).resolve().parents[1] / "backend" / "app" / "documents" / "scan_ocr"
)
LOCK = SPEC / "requirements-win-cpu.lock"


def digest(path: Path) -> str:
    with path.open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


def build(destination: Path, model_cache: Path | None) -> None:
    if (
        sys.version_info[:2] != (3, 11)
        or platform.system() != "Windows"
        or platform.machine().lower() not in {"amd64", "x86_64"}
    ):
        raise SystemExit("Use Windows x64 CPython 3.11")
    if destination.exists():
        raise SystemExit("Choose a new directory for the module")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        staging = Path(tmp)
        output = staging / "scan-ocr"
        packages = output / "packages"
        subprocess.run(
            [
                "uv",
                "pip",
                "install",
                "--no-config",
                "--python",
                sys.executable,
                "--target",
                str(staging / "wheels"),
                "--no-build",
                "--require-hashes",
                "--link-mode",
                "copy",
                "-r",
                str(LOCK),
            ],
            check=True,
        )

        # No CLI launchers bound to the build machine, tests, caches or test keys.
        def excluded(folder: str, files: list[str]) -> set[str]:
            skip = {"__pycache__", "test", "tests"}
            if Path(folder) == staging / "wheels":
                skip.add("bin")
            return set(files) & skip

        shutil.copytree(staging / "wheels", packages, ignore=excluded)
        inventory = []
        for dist in importlib.metadata.distributions(path=[str(packages)]):
            meta = dist.metadata
            license_name = (
                meta.get("License-Expression")
                or meta.get("License")
                or next(
                    (
                        c
                        for c in meta.get_all("Classifier", [])
                        if c.startswith("License ::")
                    ),
                    "See METADATA",
                )
            )
            inventory.append(
                {
                    "package": meta["Name"],
                    "version": dist.version,
                    "license": license_name.splitlines()[0][:180],
                }
            )
        models = json.loads((SPEC / "models.json").read_text("utf-8"))
        for name, details in models.items():
            folder = output / "models" / name
            folder.mkdir(parents=True)
            for filename, expected in details["files"].items():
                target = folder / filename
                if model_cache:
                    shutil.copyfile(model_cache / name / filename, target)
                else:
                    url = (
                        f"https://huggingface.co/PaddlePaddle/{name}/resolve/"
                        f"{details['revision']}/{filename}"
                    )
                    with urllib.request.urlopen(
                        url, timeout=90
                    ) as response, target.open("xb") as fh:
                        shutil.copyfileobj(response, fh)
                if digest(target) != expected:
                    raise ValueError(f"Invalid model checksum: {name}/{filename}")
        shutil.copyfile(LOCK, output / LOCK.name)
        shutil.copyfile(SPEC / "models.json", output / "models.json")
        (output / "components.json").write_text(
            json.dumps(
                sorted(inventory, key=lambda d: d["package"]),
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        with (output / "files.sha256").open("w", encoding="utf-8") as record:
            for path in sorted(output.rglob("*")):
                if path.is_file() and path.name != "files.sha256":
                    record.write(
                        f"{digest(path)}  {path.relative_to(output).as_posix()}\n"
                    )
        output.rename(destination)


def verify(folder: Path) -> None:
    for name in ("models.json", LOCK.name):
        if digest(folder / name) != digest(SPEC / name):
            raise ValueError(f"Unexpected module version: {name}")
    manifest = folder / "files.sha256"
    expected = {
        name: checksum
        for checksum, name in (
            line.split("  ", 1) for line in manifest.read_text("utf-8").splitlines()
        )
    }
    actual = {
        p.relative_to(folder).as_posix(): digest(p)
        for p in folder.rglob("*")
        if p.is_file() and p != manifest
    }
    if not actual or expected != actual:
        raise ValueError("Invalid module contents")
    for name, details in json.loads((SPEC / "models.json").read_text("utf-8")).items():
        for filename, checksum in details["files"].items():
            if actual.get(f"models/{name}/{filename}") != checksum:
                raise ValueError("Unexpected model weights")
    if "packages/paddleocr/__init__.py" not in actual:
        raise ValueError("PaddleOCR missing")
    print(f"Verified {len(actual)} files")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--model-cache", type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if not args.verify:
        build(args.directory.resolve(), args.model_cache)
    verify(args.directory.resolve())
