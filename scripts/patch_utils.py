"""Small, validated patches that preserve unrelated APK content."""

import re
import struct
import xml.etree.ElementTree as ET
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from xml.sax.saxutils import escape

from tl_serialization import BinaryReader, BinaryWriter, TLObject


class NotApplicable(Exception):
    """An expected target is missing or has an unsupported layout."""


class PatchState(Enum):
    PENDING = "pending"
    APPLIED = "applied"
    UNAVAILABLE = "unavailable"
    SKIPPED = "skipped"
    FAILED = "failed"


@dataclass
class Change:
    path: Path
    before: bytes
    after: bytes


@dataclass
class Patch(ABC):
    name: str
    required: bool = field(default=True, kw_only=True)
    status: PatchState | None = field(default=None, init=False)
    reason: str | None = field(default=None, init=False)

    @abstractmethod
    def _changes(self) -> list[Change]:
        """Inspect all targets without writing; raise NotApplicable on a mismatch."""

    def check(self) -> PatchState:
        try:
            changes = self._changes()
        except NotApplicable:
            return PatchState.UNAVAILABLE
        return (
            PatchState.PENDING
            if any(c.before != c.after for c in changes)
            else PatchState.APPLIED
        )

    def apply(self) -> None:
        self.status = None
        self.reason = None
        try:
            changes = self._changes()
        except NotApplicable as exc:
            self.reason = str(exc)
            if self.required:
                self.status = PatchState.FAILED
                raise NotApplicable(f"{self.name}: {exc}") from exc
            print(f"  ⚠️ {self.name}: skipped (optional; {exc})")
            self.status = PatchState.SKIPPED
            return
        except Exception as exc:
            self.status = PatchState.FAILED
            self.reason = str(exc)
            raise

        try:
            for change in changes:
                if change.path.read_bytes() != change.before:
                    raise RuntimeError(
                        f"{self.name}: file changed during inspection: {change.path}"
                    )
            changed = [c for c in changes if c.before != c.after]
            # ponytail: no multi-file rollback; I/O errors abort the disposable APK build.
            for change in changed:
                change.path.write_bytes(change.after)
            for change in changes:
                if change.path.read_bytes() != change.after:
                    raise RuntimeError(
                        f"{self.name}: saved content verification failed: {change.path}"
                    )
        except Exception as exc:
            self.status = PatchState.FAILED
            self.reason = str(exc)
            raise
        self.status = PatchState.APPLIED
        message = f"{len(changed)} file(s) changed" if changed else "already applied"
        print(f"  ✅ {self.name}: {message}")


def _text_change(
    path: Path,
    before: bytes,
    pattern: re.Pattern[str],
    transform: Callable[[str], str],
) -> Change | None:
    """Replace one named 'value' capture; keep every surrounding byte intact."""
    text = before.decode("utf-8")
    matches = list(pattern.finditer(text))
    if not matches:
        return None
    if len(matches) != 1:
        raise NotApplicable(f"expected one target in {path}, found {len(matches)}")
    match = matches[0]
    new_value = transform(match.group("value"))
    if transform(new_value) != new_value:
        raise ValueError(f"{path}: transform is not idempotent")
    after = text[: match.start("value")] + new_value + text[match.end("value") :]
    after_matches = list(pattern.finditer(after))
    if len(after_matches) != 1 or after_matches[0].group("value") != new_value:
        raise ValueError(f"{path}: replacement must preserve its selector")
    return Change(path, before, after.encode("utf-8"))


@dataclass
class StringResourcePatch(Patch):
    """Transform a named string across XML and binary localization resources."""

    res_dir: Path
    key: str
    replacement: str | Callable[[str], str]

    def _changes(self) -> list[Change]:
        changes = self._xml_changes() + self._binary_changes()
        if not changes:
            raise NotApplicable(f"string resource {self.key!r} not found")
        return changes

    def _xml_changes(self) -> list[Change]:
        pattern = re.compile(
            rf'<string(?=\s)(?![^>]*?/\s*>)(?=[^>]*\sname="{re.escape(self.key)}")[^>]*>'
            r"(?P<value>.*?)</string>",
            re.DOTALL,
        )

        def transform(value: str) -> str:
            if "<" in value:
                raise NotApplicable("only plain-text string resources are supported")
            text = android_string_unescape(
                ET.fromstring(f"<string>{value}</string>").text or ""
            )
            replacement = (
                self.replacement
                if isinstance(self.replacement, str)
                else self.replacement(text)
            )
            return (
                value
                if replacement == text
                else escape(android_string_escape(replacement))
            )

        changes = []
        for path in sorted(self.res_dir.glob("values*/strings.xml")):
            before = path.read_bytes()
            try:
                root = ET.fromstring(before)
            except ET.ParseError as exc:
                raise ValueError(f"{path}: invalid XML") from exc
            targets = [
                node
                for node in root
                if node.tag == "string" and node.get("name") == self.key
            ]
            if not targets:
                continue
            if len(targets) != 1 or len(targets[0]):
                raise NotApplicable(f"ambiguous or mixed-content string in {path}")
            change = _text_change(path, before, pattern, transform)
            if change is None:
                raise NotApplicable(f"unsupported string layout in {path}")
            try:
                ET.fromstring(change.after)
            except ET.ParseError as exc:
                raise ValueError(f"{path}: replacement produced invalid XML") from exc
            changes.append(change)
        return changes

    def _binary_changes(self) -> list[Change]:
        key_hash = self._java_string_hash()
        replacement = self.replacement
        transform = replacement if callable(replacement) else lambda _: replacement
        changes = []
        for path in sorted((self.res_dir.parent / "assets").glob("localization_*.bin")):
            change = self._localization_change(path, key_hash, transform)
            if change is not None:
                changes.append(change)
        return changes

    def _java_string_hash(self) -> int:
        """Return the key's Java String.hashCode() as an unsigned 32-bit value."""
        key_hash = 0
        for (unit,) in struct.iter_unpack(">H", self.key.encode("utf-16-be")):
            key_hash = (31 * key_hash + unit) & 0xFFFFFFFF
        return key_hash

    @staticmethod
    def _find_localization_entry(
        path: Path, data: bytes, key_hash: int
    ) -> tuple[int, int, str] | None:
        """Validate the entire asset and return the matching (start, end, text)."""
        reader = BinaryReader(data)
        previous_hash = -1
        target = None
        try:
            count = reader.read_int(signed=False)
            for _ in range(count):
                name_hash = reader.read_int(signed=False)
                if name_hash <= previous_hash:
                    raise ValueError(f"{path}: duplicate or unsorted localization hash")
                previous_hash = name_hash
                start = reader.position
                raw = reader.tgread_bytes()
                # Upstream emits canonical TL strings: check length encoding and padding.
                if data[start : reader.position] != TLObject.serialize_bytes(raw):
                    raise ValueError(f"{path}: invalid localization string encoding")
                text = raw.decode("utf-8")
                if name_hash == key_hash:
                    target = start, reader.position, text
        except (struct.error, BufferError) as exc:
            raise ValueError(f"{path}: truncated localization data") from exc
        if reader.position != len(data):
            raise ValueError(f"{path}: trailing localization data")
        return target

    def _localization_change(
        self, path: Path, key_hash: int, transform: Callable[[str], str]
    ) -> Change | None:
        """Replace only the TL string selected by its resource name hash."""
        before = path.read_bytes()
        target = self._find_localization_entry(path, before, key_hash)
        if target is None:
            return None

        start, end, text = target
        value = transform(text)
        if transform(value) != value:
            raise ValueError(f"{path}: transform is not idempotent")
        with BinaryWriter() as writer:
            writer.write(before[:start])
            try:
                writer.write_string(value)
            except ValueError as exc:
                raise ValueError(f"{path}: {exc}") from exc
            writer.write(before[end:])
            return Change(path, before, writer.getvalue())


@dataclass
class SmaliRegexPatch(Patch):
    work_dir: Path
    glob: str
    pattern: str
    replacement: str
    requires: tuple[str, ...] = ()
    requirements_glob: str | None = None

    def _changes(self) -> list[Change]:
        pattern = re.compile(self.pattern)
        requirements = [re.compile(p) for p in self.requires]

        def requirements_present(texts: list[str]) -> bool:
            return bool(texts) and all(
                any(p.search(text) for text in texts) for p in requirements
            )

        if "value" not in pattern.groupindex:
            raise ValueError(f"{self.name}: pattern needs a named 'value' capture")
        paths = sorted(self.work_dir.glob(f"smali*/{self.glob}"))
        if not paths:
            raise NotApplicable(f"smali file not found: {self.glob}")
        if self.requirements_glob:
            requirement_paths = sorted(
                self.work_dir.glob(f"smali*/{self.requirements_glob}")
            )
            requirement_texts = [
                path.read_text(encoding="utf-8") for path in requirement_paths
            ]
            if not requirements_present(requirement_texts):
                raise NotApplicable("required symbol or context missing")
        changes = []
        for path in paths:
            before = path.read_bytes()
            text = before.decode("utf-8")
            if not self.requirements_glob and not requirements_present([text]):
                raise NotApplicable(f"required symbol or context missing in {path}")
            change = _text_change(path, before, pattern, lambda _: self.replacement)
            if change is None:
                raise NotApplicable(f"smali target not found in {path}")
            changes.append(change)
        return changes


@dataclass
class SmaliLiteralPatch(Patch):
    work_dir: Path
    glob: str
    replacements: dict[str, str]

    def _changes(self) -> list[Change]:
        paths = sorted(self.work_dir.glob(f"smali*/{self.glob}"))
        if not paths:
            raise NotApplicable(f"smali file not found: {self.glob}")
        changes = []
        after_texts = []
        for path in paths:
            before = path.read_bytes()
            after = before.decode("utf-8")
            for old, new in self.replacements.items():
                after = after.replace(old, new)
            after_texts.append(after)
            changes.append(Change(path, before, after.encode("utf-8")))
        if not all(
            any(replacement in text for text in after_texts)
            for replacement in set(self.replacements.values())
        ):
            raise NotApplicable("resource references not found")
        return changes


@dataclass
class ResourcePatch(Patch):
    destination: Path
    source: Path

    def _changes(self) -> list[Change]:
        changes = [self._change(self.source, self.destination)]
        # Apktool splits inline XML into $name__*.xml. Apply them together.
        if self.source.suffix == ".xml":
            for part in self.source.parent.glob(f"${self.source.stem}__*.xml"):
                changes.append(self._change(part, self.destination.with_name(part.name)))
        return changes

    @staticmethod
    def _change(source: Path, destination: Path) -> Change:
        replacement = source.read_bytes()  # Missing bundled files are fatal.
        if not destination.is_file():
            raise NotApplicable(f"resource not found: {destination}")
        before = destination.read_bytes()
        # PNG signature and IHDR through width and height, excluding color format.
        is_png = replacement.startswith(b"\x89PNG\r\n\x1a\n")
        if is_png and before[:24] != replacement[:24]:
            raise NotApplicable(f"PNG format or dimensions differ: {destination}")
        return Change(destination, before, replacement)


def smali_escape(value: str) -> str:
    return value.translate(
        str.maketrans({"\\": "\\\\", '"': '\\"', "\n": "\\n", "\r": "\\r", "\t": "\\t"})
    )


def android_string_escape(value: str) -> str:
    """Escape characters interpreted specially by Android string resources."""
    escapes = {"\\": "\\\\", '"': '\\"', "'": "\\'", "@": "\\@", "?": "\\?"}
    if value != " ".join(value.split()):
        escapes.update({c: f"\\u{ord(c):04x}" for c in value if c.isspace()})
    return value.translate(str.maketrans(escapes))


def android_string_unescape(value: str) -> str:
    """Decode Android escapes and quote delimiters before transforming text."""
    return re.sub(
        r'\\(?:u([0-9a-fA-F]{4})|(.))|"',
        lambda m: (
            chr(int(m[1], 16))
            if m[1]
            else {"n": "\n", "r": "\r", "t": "\t"}.get(m[2], m[2] or "")
        ),
        value,
    )
