#!/usr/bin/env python3
"""Patch a decompiled NagramXF APK to look like stock Telegram."""

import argparse
import re
import sys
from collections.abc import Callable
from pathlib import Path

from patch_utils import (
    NotApplicable,
    Patch,
    PatchState,
    ResourcePatch,
    SmaliLiteralPatch,
    SmaliRegexPatch,
    StringResourcePatch,
    smali_escape,
)

_OVERLAY_DIR = Path(__file__).parent / "overlay"
_PACKAGE_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9_]*(\.[a-zA-Z][a-zA-Z0-9_]*)+$")


def _apply(patches: list[Patch]) -> list[Patch]:
    for patch in patches:
        patch.apply()
    return patches


def _branding_transform(app_name: str) -> Callable[[str], str]:
    names = {app_name, "Nagram XF", "Nagram X", "ناگرام"}
    pattern = re.compile(
        "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
        + r"|(?P<marker>^N-| N$|-N$)"
    )
    # Protect the desired name from repeated replacements and branding markers.
    return lambda text: pattern.sub(
        lambda m: "" if m.group("marker") else app_name, text
    )


def patch_app_name(work_dir: Path, app_name: str) -> list[Patch]:
    print("📝 App name")
    res = work_dir / "res"
    strip_branding = _branding_transform(app_name)
    smali_name = smali_escape(app_name)
    patches: list[Patch] = [
        StringResourcePatch("NagramX string", res, "NagramX", app_name),
        StringResourcePatch("AppName string", res, "AppName", app_name),
        StringResourcePatch("Nagram string", res, "Nagram", app_name, required=False),
        StringResourcePatch("NekoX string", res, "NekoX", app_name, required=False),
        StringResourcePatch(
            "CustomTitleHint", res, "CustomTitleHint", strip_branding, required=False
        ),
        StringResourcePatch(
            "NekoSettings", res, "NekoSettings", strip_branding, required=False
        ),
        SmaliRegexPatch(
            "NaConfig default",
            work_dir,
            "**/nagram/NaConfig.smali",
            rf'"CustomTitle"[^"]*"(?P<value>Nagram XF?|{re.escape(smali_name)})"',
            smali_name,
            required=False,
        ),
        SmaliRegexPatch(
            "Version string",
            work_dir,
            "**/utils/AndroidUtil.smali",
            rf'"(?P<value>Nagram XF?|{re.escape(smali_name)}) v"',
            smali_name,
            required=False,
        ),
    ]
    return _apply(patches)


def patch_dns_resolver_label(work_dir: Path) -> list[Patch]:
    print("🌐 Built-in DNS resolver label")
    patches: list[Patch] = [
        SmaliRegexPatch(
            "Built-in DNS resolver label",
            work_dir,
            "**/settings/NekoGeneralSettingsActivity.smali",
            r"R\$string;->(?P<value>NagramX|Default):I",
            "Default",
            requires=(r"\bDefault:I\b",),
            requirements_glob="**/messenger/R$string.smali",
            required=False,
        )
    ]
    return _apply(patches)


def patch_icon_previews(work_dir: Path) -> list[Patch]:
    print("🎨 Icon previews")
    patches: list[Patch] = [
        SmaliLiteralPatch(
            "Icon previews",
            work_dir,
            "**/LauncherIconController$LauncherIcon.smali",
            {
                "R$color;->nagram_block_round_background:I": "R$drawable;->icon_background:I",
                "R$color;->nagram_dark_blue_background:I": "R$drawable;->icon_background:I",
                "R$drawable;->ic_launcher_nagram_blue_foreground:I": "R$mipmap;->icon_foreground:I",
                "R$drawable;->ic_launcher_nagram_dark_blue_foreground:I": "R$mipmap;->icon_foreground:I",
            },
            required=False,
        )
    ]
    return _apply(patches)


def patch_overlay(work_dir: Path) -> list[Patch]:
    print("🖼️  Overlay resource replacements")
    patches: list[Patch] = [
        ResourcePatch(
            str(src.relative_to(_OVERLAY_DIR)),
            work_dir / src.relative_to(_OVERLAY_DIR),
            src,
        )
        for src in sorted(_OVERLAY_DIR.rglob("*"))
        if src.is_file()
    ]
    if not patches:
        raise ValueError("bundled overlay directory is missing or empty")
    return _apply(patches)


def patch_package_id(work_dir: Path, new_package: str) -> None:
    print("📦 Package ID")
    if not _PACKAGE_RE.fullmatch(new_package):
        raise ValueError(f"Invalid Android package ID: {new_package}")
    manifest_path = work_dir / "AndroidManifest.xml"
    manifest_text = manifest_path.read_text(encoding="utf-8")
    match = re.search(r'package="([^"]+)"', manifest_text)
    if not match:
        raise NotApplicable("AndroidManifest.xml missing package attribute")
    old_package = match.group(1)
    if old_package == new_package:
        print(f"  ✅ Package ID: already {new_package}")
        return
    if 'android:name=".' in manifest_text:
        raise NotApplicable("AndroidManifest.xml contains relative android:name entries")

    targets = [manifest_path]
    res_xml_dir = work_dir / "res" / "xml"
    if res_xml_dir.is_dir():
        targets.extend(sorted(res_xml_dir.rglob("*.xml")))
    for smali_dir in sorted(work_dir.glob("smali*")):
        if smali_dir.is_dir():
            targets.extend(sorted(smali_dir.rglob("*.smali")))

    updated = 0
    for path in targets:
        text = path.read_text(encoding="utf-8")
        if old_package in text:
            path.write_text(text.replace(old_package, new_package), encoding="utf-8")
            updated += 1
    print(f"  ✅ Package ID ({old_package} -> {new_package}): {updated} file(s) changed")


def patch_choreographer_bg_idle(work_dir: Path) -> None:
    print("🔋 Choreographer background idle")
    matches = sorted(
        work_dir.glob("smali*/org/telegram/messenger/utils/Choreographer60FpsContent.smali")
    )
    if not matches:
        print("  ⚠️ Choreographer background idle: skipped (class not present)")
        return
    if len(matches) != 1:
        raise NotApplicable(
            f"expected 1 Choreographer60FpsContent.smali, found {len(matches)}"
        )

    smali_path = matches[0]
    text = smali_path.read_text(encoding="utf-8")
    method_re = re.compile(
        r"(?P<header>\.method public doFrame\(J\)V\s*\n\s*\.locals (?P<locals>\d+)\n)"
        r"(?P<body>.*?)"
        r"(?P<footer>\n\.end method)",
        re.DOTALL,
    )
    match = method_re.search(text)
    if not match:
        raise NotApplicable("doFrame(J)V not found in Choreographer60FpsContent.smali")
    if int(match.group("locals")) < 4:
        raise NotApplicable(f"doFrame(J)V .locals too small: {match.group('locals')}")

    body = match.group("body")
    if "ApplicationLoader;->mainInterfacePaused:Z" in body:
        print("  ✅ Choreographer background idle: already applied")
        return
    if (
        "mLastVsyncNs:J" not in body
        or "mChoreographer:Landroid/view/Choreographer;" not in body
    ):
        raise NotApplicable("unexpected doFrame(J)V body layout")

    guard = (
        "\n"
        "    sget-boolean v0, Lorg/telegram/messenger/ApplicationLoader;->mainInterfacePaused:Z\n"
        "\n"
        "    if-eqz v0, :cond_bg_active\n"
        "\n"
        "    const-wide/16 v0, 0x0\n"
        "\n"
        "    iput-wide v0, p0, Lorg/telegram/messenger/utils/Choreographer60FpsContent;->mLastVsyncNs:J\n"
        "\n"
        "    iget-object v0, p0, Lorg/telegram/messenger/utils/Choreographer60FpsContent;->mChoreographer:Landroid/view/Choreographer;\n"
        "\n"
        "    const-wide/16 v2, 0x1f4\n"
        "\n"
        "    invoke-virtual {v0, p0, v2, v3}, Landroid/view/Choreographer;->postFrameCallbackDelayed(Landroid/view/Choreographer$FrameCallback;J)V\n"
        "\n"
        "    return-void\n"
        "\n"
        "    :cond_bg_active\n"
    )
    updated = text[: match.end("header")] + guard + text[match.end("header") :]
    smali_path.write_text(updated, encoding="utf-8")
    print("  ✅ Choreographer background idle: 1 file(s) changed")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work_dir", type=Path, help="apktool output directory")
    parser.add_argument("app_name", help="replacement app name")
    parser.add_argument(
        "--package-id", default="", help="optional replacement Android package ID"
    )
    args = parser.parse_args()
    if not (args.work_dir / "apktool.yml").is_file():
        parser.error(
            "work_dir must be an apktool output directory containing apktool.yml"
        )
    if not args.app_name.strip() or any(
        ord(c) < 32 or 0xD800 <= ord(c) <= 0xDFFF or ord(c) in (0xFFFE, 0xFFFF)
        for c in args.app_name
    ):
        parser.error(
            "app_name must be nonempty and contain no control or invalid XML characters"
        )
    if args.package_id and not _PACKAGE_RE.fullmatch(args.package_id):
        parser.error(f"invalid --package-id: {args.package_id}")
    try:
        patches = patch_app_name(args.work_dir, args.app_name)
        patches += patch_dns_resolver_label(args.work_dir)
        patches += patch_icon_previews(args.work_dir)
        patches += patch_overlay(args.work_dir)
        patch_choreographer_bg_idle(args.work_dir)
        if args.package_id:
            patch_package_id(args.work_dir, args.package_id)
    except NotApplicable as exc:
        sys.exit(f"❌ Required patch unavailable: {exc}")
    skipped = [patch for patch in patches if patch.status is PatchState.SKIPPED]
    if skipped:
        print(
            f"⚠️ Patches completed with {len(skipped)} optional skip(s): "
            + ", ".join(patch.name for patch in skipped)
        )
    else:
        print("✅ All patches applied.")


if __name__ == "__main__":
    main()
