"""Small, validated patches that preserve unrelated XML and smali formatting."""

import re
import xml.etree.ElementTree as ET
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from xml.sax.saxutils import escape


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
class XmlStringPatch(Patch):
    """Transform literal text, encoding it for Android and XML at the boundary."""

    res_dir: Path
    key: str
    replacement: str | Callable[[str], str]

    def _changes(self) -> list[Change]:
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
        if not changes:
            raise NotApplicable(f"string resource {self.key!r} not found")
        return changes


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
        replacement = self.source.read_bytes()  # Missing bundled files are fatal.
        if not self.destination.exists():
            raise NotApplicable(f"resource not found: {self.destination}")
        return [Change(self.destination, self.destination.read_bytes(), replacement)]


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
