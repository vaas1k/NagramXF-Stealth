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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work_dir", type=Path, help="apktool output directory")
    parser.add_argument("app_name", help="replacement app name")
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
    try:
        patches = patch_app_name(args.work_dir, args.app_name)
        patches += patch_dns_resolver_label(args.work_dir)
        patches += patch_icon_previews(args.work_dir)
        patches += patch_overlay(args.work_dir)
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
