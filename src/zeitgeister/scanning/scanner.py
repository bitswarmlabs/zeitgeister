"""Find the media files in a gallery. Only ever reads from the gallery root."""

import os
import stat
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path

from zeitgeister.media import media_type_for
from zeitgeister.models import PAGE_NAMES, Gallery, ScannedFile, ScanScope


class InvalidSubdirError(ValueError):
    pass


@dataclass(frozen=True)
class ScanWarning:
    path: str  # relative to the gallery root, "" for the root itself
    message: str

    def __str__(self) -> str:
        return f"{self.path or '.'}: {self.message}"


@dataclass
class ScanResult:
    scope: ScanScope
    files: list[ScannedFile] = field(default_factory=list)
    warnings: list[ScanWarning] = field(default_factory=list)
    unreadable_dirs: set[str] = field(default_factory=set)
    # Files that exist but could not be examined; their rows are left alone.
    skipped: set[str] = field(default_factory=set)
    # False when the requested subdirectory does not exist.
    found: bool = True


class Scanner(ABC):
    @abstractmethod
    def scan(self, gallery: Gallery, subdir: str = "") -> ScanResult: ...

    @abstractmethod
    def has_directory(self, gallery: Gallery, subdir: str) -> bool:
        """Whether `subdir` is a directory that could be scanned."""


class FilesystemScanner(Scanner):
    def has_directory(self, gallery: Gallery, subdir: str) -> bool:
        try:
            subdir = self._check_subdir(gallery, subdir)
            return (Path(gallery.path) / subdir).is_dir()
        except InvalidSubdirError, OSError:
            return False

    def scan(self, gallery: Gallery, subdir: str = "") -> ScanResult:
        subdir = self._check_subdir(gallery, subdir)
        result = ScanResult(ScanScope(subdir, gallery.recursive))
        root = Path(gallery.path)
        pending = [subdir]
        while pending:
            self._scan_directory(root, pending.pop(), result, pending)
        result.files.sort(key=lambda file: file.path)
        return result

    def _check_subdir(self, gallery: Gallery, subdir: str) -> str:
        if subdir.startswith("/") or "\0" in subdir:
            raise InvalidSubdirError(subdir)
        parts = [part for part in subdir.split("/") if part not in ("", ".")]
        # ".." is covered by the hidden-name check.
        if any(part.startswith(".") or part in PAGE_NAMES for part in parts):
            raise InvalidSubdirError(subdir)
        if parts and not gallery.recursive:
            raise InvalidSubdirError(subdir)

        current = Path(gallery.path)
        for part in parts:
            current /= part
            if current.is_symlink():
                raise InvalidSubdirError(subdir)
        return "/".join(parts)

    def _scan_directory(
        self, root: Path, directory: str, result: ScanResult, pending: list[str]
    ) -> None:
        try:
            with os.scandir(root / directory) as entries:
                listing = list(entries)
        except OSError as exc:
            if directory == result.scope.subdir and directory:
                result.found = not isinstance(
                    exc, FileNotFoundError | NotADirectoryError
                )
            result.unreadable_dirs.add(directory)
            result.warnings.append(
                ScanWarning(directory, f"cannot read directory: {exc.strerror}")
            )
            return

        for entry in listing:
            if entry.name.startswith("."):
                continue
            path = f"{directory}/{entry.name}" if directory else entry.name
            try:
                if entry.is_dir(follow_symlinks=False):
                    if not result.scope.recursive:
                        continue
                    if entry.name in PAGE_NAMES:
                        result.warnings.append(
                            ScanWarning(path, "skipped: reserved directory name")
                        )
                    else:
                        pending.append(path)
                    continue
                file = self._examine(root, path, entry)
            except OSError as exc:
                result.skipped.add(path)
                result.warnings.append(
                    ScanWarning(path, f"cannot read file: {exc.strerror}")
                )
                continue
            if file is not None:
                result.files.append(file)

    def _examine(
        self, root: Path, path: str, entry: os.DirEntry[str]
    ) -> ScannedFile | None:
        media_type = media_type_for(entry.name)
        if media_type is None:
            return None
        if entry.is_symlink():
            target = Path(entry.path).resolve()
            if not target.is_relative_to(root.resolve()):
                return None
        try:
            info = entry.stat()
        except FileNotFoundError:  # broken link, or removed mid-scan
            return None
        if not stat.S_ISREG(info.st_mode):
            return None
        try:
            path.encode()
        except UnicodeEncodeError:
            raise OSError(0, "file name is not valid UTF-8") from None
        return ScannedFile(
            path=path,
            kind=media_type.kind,
            mime_type=media_type.mime_type,
            size=info.st_size,
            mtime_ns=info.st_mtime_ns,
        )
