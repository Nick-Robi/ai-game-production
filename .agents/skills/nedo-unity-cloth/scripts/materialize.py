import argparse
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import stat
from zipfile import BadZipFile, ZipFile

RESOURCES = Path(__file__).resolve().parents[1] / "resources"
MANIFEST_SHA256 = "6a93e64ba5f89e6c1cb77b0ea1d9bfc4e9e8b9d0224464848a26f4c6533c13cd"


def verified_files(resources):
    raw = (resources / "manifest.json").read_bytes()
    if sha256(raw).hexdigest() != MANIFEST_SHA256:
        raise ValueError("Manifest digest mismatch")
    manifest = json.loads(raw)
    payload = (resources / "nedo.zip").read_bytes()
    if sha256(payload).hexdigest() != manifest["archive_sha256"]:
        raise ValueError("Archive digest mismatch")
    expected = manifest["files"]
    files = {}
    with ZipFile(io.BytesIO(payload)) as bundle:
        if bundle.namelist() != sorted(expected):
            raise ValueError("Archive inventory mismatch")
        for entry in bundle.infolist():
            name = entry.filename
            if (not stat.S_ISREG(entry.external_attr >> 16)
                    or entry.orig_filename != name
                    or not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*(/[A-Za-z0-9_-][A-Za-z0-9_.-]*)*", name)):
                raise ValueError(f"Unsafe entry {name}")
            data = bundle.read(entry)
            if sha256(data).hexdigest() != expected[name]:
                raise ValueError(f"Digest mismatch for {name}")
            files[name] = data
    for name in ("LICENSE", "NOTICE"):
        if (resources / name).read_bytes() != files[name].rstrip(b"\n") + b"\n":
            raise ValueError(f"Attribution mismatch for {name}")
    return files


def materialize(destination, resources=RESOURCES):
    files = verified_files(resources)
    if (not destination.name or ".." in destination.parts or ":" in destination.name
            or destination.name.endswith((" ", "."))):
        raise ValueError("Choose a fresh directory")
    parent = destination.parent.resolve(strict=True)
    target = parent / destination.name
    if {"game", "product", "assets"} & {p.casefold() for p in target.parts}:
        raise ValueError("Choose an authoring directory outside game, product and Assets")
    target.mkdir(mode=0o700)
    for name, data in files.items():
        path = target / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(data)
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Verify and unpack the NeDO Unity prototype offline")
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        print(materialize(args.destination))
    except (OSError, BadZipFile, ValueError) as error:
        parser.error(str(error))
