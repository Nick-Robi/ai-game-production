import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess
import zipfile

REV = "36dc16fef9c55b35ce5e59367e12b9b5c24fdfe0"
ROOT_FILES = ("LICENSE", "NOTICE", "README.md", "tools/convert_nedo_weights.py",
              "tools/tests/test_convert_nedo_weights.py")


def build(repo, output):
    def git(*args, data=None):
        return subprocess.check_output(
            ["git", "--no-replace-objects", "-C", str(repo), *args], input=data
        )

    tree = git("ls-tree", "-rz", REV, "--", *ROOT_FILES, "unity").split(b"\0")
    entries = {}
    for line in tree[:-1]:
        header, name = line.split(b"\t", 1)
        mode, kind, oid = header.split()
        if mode != b"100644" or kind != b"blob":
            raise ValueError(line)
        entries[name.decode("ascii")] = oid
    if len(entries) != 78 or not set(ROOT_FILES).issubset(entries):
        raise ValueError("Incomplete source tree")
    blobs = io.BytesIO(git("cat-file", "--batch", data=b"\n".join(entries.values()) + b"\n"))
    files = {}
    for name, oid in entries.items():
        key, kind, size = blobs.readline().split()
        blob = blobs.read(int(size))
        if key != oid or kind != b"blob" or len(blob) != int(size) or blobs.read(1) != b"\n":
            raise ValueError(name)
        files[name] = blob
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as bundle:
        for name in sorted(files):
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            bundle.writestr(info, files[name])
    manifest = {
        "source": "https://github.com/Nick-Robi/nedo-unity-cloth",
        "commit": REV,
        "archive_sha256": hashlib.sha256(archive.getvalue()).hexdigest(),
        "files": {name: hashlib.sha256(blob).hexdigest() for name, blob in files.items()},
    }
    output.mkdir(exist_ok=False)
    (output / "nedo.zip").write_bytes(archive.getvalue())
    (output / "manifest.json").write_bytes((json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode())
    for name in ("LICENSE", "NOTICE"):
        (output / name).write_bytes(files[name].rstrip(b"\n") + b"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("repo", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    build(args.repo, args.output)
