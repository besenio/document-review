"""Collect stage: fingerprint a custodian's source files (chain of custody).

Writes a manifest with every file's relative path, size and SHA-256, plus a hash of the
whole manifest. `verify_manifest` recomputes it later to prove the data hasn't changed.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

CHUNK_SIZE = 1024 * 1024


@dataclass(frozen=True)
class FileEntry:
    relative_path: str
    bytes: int
    sha256: str


@dataclass
class Manifest:
    custodian: str
    source_path: str
    created_at: str
    file_count: int
    total_bytes: int
    manifest_sha256: str
    files: list[FileEntry] = field(default_factory=list)


@dataclass
class VerifyResult:
    missing: list[str]
    added: list[str]
    changed: list[str]

    @property
    def ok(self) -> bool:
        return not (self.missing or self.added or self.changed)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _iter_files(source: Path) -> list[Path]:
    """All regular files under source, skipping hidden ones, in a stable order."""
    files = [
        p
        for p in source.rglob("*")
        if p.is_file() and not any(part.startswith(".") for part in p.relative_to(source).parts)
    ]
    return sorted(files, key=lambda p: p.relative_to(source).as_posix())


def _manifest_hash(entries: list[FileEntry]) -> str:
    digest = hashlib.sha256()
    for entry in entries:
        digest.update(f"{entry.relative_path}\t{entry.bytes}\t{entry.sha256}\n".encode())
    return digest.hexdigest()


def build_manifest(custodian: str, source: Path) -> Manifest:
    if not source.is_dir():
        raise FileNotFoundError(f"Source folder not found: {source}")

    entries = [
        FileEntry(
            relative_path=path.relative_to(source).as_posix(),
            bytes=path.stat().st_size,
            sha256=sha256_file(path),
        )
        for path in _iter_files(source)
    ]
    return Manifest(
        custodian=custodian,
        source_path=str(source),
        created_at=datetime.now(UTC).isoformat(),
        file_count=len(entries),
        total_bytes=sum(e.bytes for e in entries),
        manifest_sha256=_manifest_hash(entries),
        files=entries,
    )


def write_manifest(manifest: Manifest, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{manifest.custodian}.json"
    out_path.write_text(json.dumps(asdict(manifest), indent=2))
    return out_path


def load_manifest(path: Path) -> Manifest:
    data = json.loads(path.read_text())
    data["files"] = [FileEntry(**f) for f in data["files"]]
    return Manifest(**data)


def verify_manifest(manifest: Manifest, source: Path) -> VerifyResult:
    expected = {f.relative_path: f for f in manifest.files}
    current = {f.relative_path: f for f in build_manifest(manifest.custodian, source).files}

    return VerifyResult(
        missing=sorted(expected.keys() - current.keys()),
        added=sorted(current.keys() - expected.keys()),
        changed=sorted(
            path
            for path in expected.keys() & current.keys()
            if expected[path].sha256 != current[path].sha256
        ),
    )