#!/usr/bin/env python3
"""Patch a decompiled NagramXF APK to look like stock Telegram."""

import argparse
import json
import re
import sys
from collections.abc import Callable, Iterator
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
_APP_HASH_RE = re.compile(r"^[0-9a-fA-F]{32}$")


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
                "R$drawable;->nxf_azure_bg:I": "R$drawable;->icon_background:I",
                "R$drawable;->nxf_canary_bg:I": "R$drawable;->icon_background:I",
                "R$drawable;->nxf_duet_fg:I": "R$mipmap;->icon_foreground:I",
            },
            required=False,
        )
    ]
    return _apply(patches)


def _overlay_targets(path: Path) -> Iterator[Path]:
    yield path
    if path.stem == "ic_launcher_nagram_blue":
        for variant in ("duet", "canary"):
            icon = path.with_stem(f"ic_launcher_nxf_{variant}")
            yield icon
            if path.suffix == ".xml":
                yield Path("res/mipmap-anydpi-v33") / icon.name
    elif path.name == "nagram_notification.xml":
        yield Path("res/drawable/nxf_notification.xml")
        yield Path("res/drawable/nxf_duet_mark.xml")


def patch_overlay(work_dir: Path) -> list[Patch]:
    print("🖼️  Overlay resource replacements")
    patches: list[Patch] = [
        ResourcePatch(str(path), work_dir / path, src, required=False)
        for src in sorted(_OVERLAY_DIR.rglob("*"))
        if src.is_file() and not src.name.startswith("$")
        for path in _overlay_targets(src.relative_to(_OVERLAY_DIR))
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


def patch_telegram_api(work_dir: Path, app_id: int, app_hash: str) -> None:
    print("🔑 Telegram API credentials")
    if app_id <= 0:
        raise ValueError("app_id must be positive")
    if not _APP_HASH_RE.fullmatch(app_hash):
        raise ValueError("app_hash must be a 32-character hex string")
    app_hash = app_hash.lower()
    hex_id = f"0x{app_id:x}"

    bc_files = sorted(work_dir.glob("smali*/org/telegram/messenger/BuildConfig.smali"))
    bv_files = sorted(work_dir.glob("smali*/org/telegram/messenger/BuildVars.smali"))
    if len(bc_files) != 1 or len(bv_files) != 1:
        raise NotApplicable(
            f"expected 1 BuildConfig.smali and 1 BuildVars.smali, found {len(bc_files)} and {len(bv_files)}"
        )

    changed = 0
    bc_text = bc_files[0].read_text(encoding="utf-8")
    bc_new, n_id = re.subn(
        r"(\.field public static final APP_ID:I = )0x[0-9a-fA-F]+",
        rf"\g<1>{hex_id}",
        bc_text,
    )
    bc_new, n_hash = re.subn(
        r'(\.field public static final APP_HASH:Ljava/lang/String; = ")[^"]+(")',
        rf"\g<1>{app_hash}\g<2>",
        bc_new,
    )
    if n_id != 1 or n_hash != 1:
        raise NotApplicable(f"unexpected BuildConfig.smali layout (id={n_id}, hash={n_hash})")
    if bc_new != bc_text:
        bc_files[0].write_text(bc_new, encoding="utf-8")
        changed += 1

    bv_text = bv_files[0].read_text(encoding="utf-8")
    bv_new, n_bv_id = re.subn(
        r"const(?:/(?:4|16|high16))? (v\d+), 0x[0-9a-fA-F]+(\s*(?:\n\s*\.line \d+)?\s*\n\s*sput \1, Lorg/telegram/messenger/BuildVars;->APP_ID:I)",
        rf"const \1, {hex_id}\2",
        bv_text,
    )
    bv_new, n_bv_hash = re.subn(
        r'const-string (v\d+), "[^"]+"(\s*(?:\n\s*\.line \d+)?\s*\n\s*sput-object \1, Lorg/telegram/messenger/BuildVars;->APP_HASH:Ljava/lang/String;)',
        rf'const-string \1, "{app_hash}"\2',
        bv_new,
    )
    if n_bv_id < 1 or n_bv_hash < 1:
        raise NotApplicable(
            f"unexpected BuildVars.smali layout (id={n_bv_id}, hash={n_bv_hash})"
        )
    if bv_new != bv_text:
        bv_files[0].write_text(bv_new, encoding="utf-8")
        changed += 1

    nx_files = sorted(work_dir.glob("smali*/tw/nekomimi/nekogram/NekoXConfig.smali"))
    if len(nx_files) > 1:
        raise NotApplicable(f"expected at most 1 NekoXConfig.smali, found {len(nx_files)}")
    if len(nx_files) == 1:
        nx_text = nx_files[0].read_text(encoding="utf-8")
        nx_new, n_nx_id = re.subn(
            r"(\.method public static currentAppId\(\)I.*?)"
            r"const(?:/(?:4|16|high16))? (v\d+), 0x[0-9a-fA-F]+(\s*\n\s*return \2\b)"
            r"(.*?\n\.end method)",
            rf"\g<1>const \2, {hex_id}\3\4",
            nx_text,
            flags=re.DOTALL,
        )
        nx_new, n_nx_hash = re.subn(
            r"(\.method public static currentAppHash\(\)Ljava/lang/String;.*?)"
            r'const-string (v\d+), "[^"]+"(\s*\n\s*return-object \2\b)'
            r"(.*?\n\.end method)",
            rf'\g<1>const-string \2, "{app_hash}"\3\4',
            nx_new,
            flags=re.DOTALL,
        )
        if n_nx_id != 1 or n_nx_hash != 1:
            raise NotApplicable(
                f"unexpected NekoXConfig.smali layout (id={n_nx_id}, hash={n_nx_hash})"
            )
        if nx_new != nx_text:
            nx_files[0].write_text(nx_new, encoding="utf-8")
            changed += 1

    msg = f"{changed} file(s) changed" if changed else "already applied"
    print(f"  ✅ Telegram API credentials: {msg}")


def patch_google_services(work_dir: Path, gs_path: Path) -> list[Patch]:
    print("🔔 Firebase (google-services.json)")
    data = json.loads(gs_path.read_text(encoding="utf-8"))
    project_info = data["project_info"]
    client = data["client"][0]
    mapping = {
        "gcm_defaultSenderId": project_info["project_number"],
        "project_id": project_info["project_id"],
        "google_storage_bucket": project_info["storage_bucket"],
        "google_app_id": client["client_info"]["mobilesdk_app_id"],
        "google_api_key": client["api_key"][0]["current_key"],
        "google_crash_reporting_api_key": client["api_key"][0]["current_key"],
    }
    res = work_dir / "res"
    patches: list[Patch] = [
        StringResourcePatch(key, res, key, value) for key, value in mapping.items()
    ]
    return _apply(patches)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work_dir", type=Path, help="apktool output directory")
    parser.add_argument("app_name", help="replacement app name")
    parser.add_argument(
        "--package-id", default="", help="optional replacement Android package ID"
    )
    parser.add_argument("--app-id", default="", help="optional Telegram APP_ID")
    parser.add_argument("--app-hash", default="", help="optional Telegram APP_HASH")
    parser.add_argument(
        "--google-services",
        type=Path,
        default=None,
        help="optional path to google-services.json",
    )
    parser.add_argument(
        "--credentials-only",
        action="store_true",
        help="apply only --app-id/--app-hash/--google-services patches",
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
    if bool(args.app_id) != bool(args.app_hash):
        parser.error("--app-id and --app-hash must be provided together")
    if args.app_id:
        try:
            app_id_val = int(args.app_id)
        except ValueError:
            parser.error(f"invalid --app-id: {args.app_id}")
        if app_id_val <= 0:
            parser.error("--app-id must be positive")
        if not _APP_HASH_RE.fullmatch(args.app_hash):
            parser.error("--app-hash must be a 32-character hex string")
    if args.google_services is not None and not args.google_services.is_file():
        parser.error(f"google-services file not found: {args.google_services}")
    try:
        patches: list[Patch] = []
        if not args.credentials_only:
            patches += patch_app_name(args.work_dir, args.app_name)
            patches += patch_dns_resolver_label(args.work_dir)
            patches += patch_icon_previews(args.work_dir)
            patches += patch_overlay(args.work_dir)
            patch_choreographer_bg_idle(args.work_dir)
            if args.package_id:
                patch_package_id(args.work_dir, args.package_id)
        if args.app_id:
            patch_telegram_api(args.work_dir, int(args.app_id), args.app_hash)
        if args.google_services is not None:
            patches += patch_google_services(args.work_dir, args.google_services)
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
