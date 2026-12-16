# Overlay Source Mappings

This file records where every file under `scripts/overlay/` came from. Keep it
outside that directory because `patch_overlay()` treats every file below
`scripts/overlay/` as an APK replacement.

The overlay replaces resources used by a clean/default installation and all
notification icon choices. Optional launcher styles remain original except
Blue, whose resources are also hardcoded by Contacts and other system surfaces.

## Paths

| Name      | Path                          |
|-----------|-------------------------------|
| `OVERLAY` | `scripts/overlay/res`         |
| `NX`      | `app/NagramXF-decompiled/res` |
| `TG`      | `app/Telegram-decompiled/res` |

## Replacements

| Count | Overlay destination                                                | Source                                                | Scope / responsibility                                       |
|------:|--------------------------------------------------------------------|-------------------------------------------------------|--------------------------------------------------------------|
|     1 | `OVERLAY/drawable/icplaceholder.jpg`                               | Repository-owned neutral image                        | Camera placeholder                                           |
|     1 | `OVERLAY/mipmap-anydpi/ic_launcher_nagram_dark_blue.xml`           | `NX/mipmap-anydpi/ic_launcher_dr.xml`                 | Default application and launcher adaptive icon               |
|     1 | `OVERLAY/mipmap-anydpi/ic_launcher_nagram_dark_blue_round.xml`     | `NX/mipmap-anydpi/ic_launcher_dr_round.xml`           | Default round adaptive icon                                  |
|     5 | `OVERLAY/mipmap-{density}/ic_launcher_nagram_dark_blue.png`        | `NX/mipmap-{density}/ic_launcher_dr.png`              | Default legacy launcher icon                                 |
|     5 | `OVERLAY/mipmap-{density}/ic_launcher_nagram_dark_blue_round.png`  | `NX/mipmap-{density}/ic_launcher_dr_round.png`        | Default legacy round icon                                    |
|     1 | `OVERLAY/mipmap-anydpi/ic_launcher_nagram_blue.xml`                | `NX/mipmap-anydpi/ic_launcher_dr.xml`                 | Contacts, QR, update screen, and intent-filter adaptive icon |
|     1 | `OVERLAY/mipmap-anydpi/ic_launcher_nagram_blue_round.xml`          | `NX/mipmap-anydpi/ic_launcher_dr_round.xml`           | Android account and round system icon                        |
|     5 | `OVERLAY/mipmap-{density}/ic_launcher_nagram_blue.png`             | `NX/mipmap-{density}/ic_launcher_dr.png`              | Legacy Contacts and system icon                              |
|     5 | `OVERLAY/mipmap-{density}/ic_launcher_nagram_blue_round.png`       | `NX/mipmap-{density}/ic_launcher_dr_round.png`        | Legacy account and round system icon                         |
|     4 | `OVERLAY/drawable-{notification_density}/nagramx_notification.png` | `TG/drawable-{notification_density}/notification.png` | Default message notification and sessions UI                 |
|     1 | `OVERLAY/drawable-anydpi/nagram_notification.xml`                  | `NX/drawable/send_plane_24.xml`                       | Any-density Nagram notification choice                       |
|     4 | `OVERLAY/drawable-{notification_density}/nagram_notification.png`  | `TG/drawable-{notification_density}/notification.png` | Density-specific Nagram notification choice                  |
|     4 | `OVERLAY/drawable-{notification_density}/neko_notification.png`    | `TG/drawable-{notification_density}/notification.png` | Neko notification choice and `NotificationsService`          |
|     1 | `OVERLAY/drawable-anydpi/nagramx_outline.xml`                      | `NX/drawable/send_plane_24.xml`                       | Settings entry in the default navigation drawer              |
|     1 | `OVERLAY/drawable-v31/nxf_splash.xml`                              | `NX/drawable/tg_splash_320.xml`                       | Animated splash with references renamed to `$nxf_splash__*`  |
|     4 | `OVERLAY/drawable-v31/$nxf_splash__{0,1,2,3}.xml`                  | `NX/drawable/$tg_splash_320__{0,1,2,3}.xml`           | 320 dp splash vector and three animators                     |

## Notes

`{density}` expands to `mdpi`, `hdpi`, `xhdpi`, `xxhdpi`, and `xxxhdpi`.
Launcher PNGs must match at 48, 72, 96, 144, and 192 px square, respectively.

`{notification_density}` expands to `mdpi`, `hdpi`, `xhdpi`, and `xxhdpi`.

`NX` sources are stock Telegram resources already bundled in NagramXF. `TG` is
used for notification PNGs because NagramXF stores its stock notification icon
as WebP, while these destinations must remain PNG files. Their dimensions match
at 24, 36, 48, and 72 pixels; do not copy WebP bytes into `.png` paths.

Dark Blue is the application and enabled launcher alias on a clean install.
Blue is also selectable, but the same resource IDs are hardcoded for Contacts,
account metadata, QR codes, the blocking-update screen, and intent filters.
Consequently, selecting Blue intentionally produces Telegram artwork on this
branch. Other optional launcher families retain their original artwork.

`patch_icon_previews()` points the Blue and Dark Blue enum entries at the same
existing background and foreground resources as Telegram. This covers both the
icon selector and its confirmation bulletin without changing shared colors or
adding selector-specific composite artwork.

`nagramx_notification` is the default notification choice.
`nagram_notification` and `neko_notification` are selectable alternatives, and
`neko_notification` is also used by `NotificationsService`. All choices render
Telegram without modifying smali.

In build 1259, `ic_launcher_nxf_duet` is the Stable default and supplies Contacts
and account icons in both builds. `ic_launcher_nxf_canary` is the Canary-only
default. Both icons reuse the `ic_launcher_nagram_blue` PNGs at matching densities
and its `mipmap-anydpi` XML for both `mipmap-anydpi` and `mipmap-anydpi-v33`.
`patch_icon_previews()` covers `BRAND` and `DUET`.
`drawable/nxf_notification.xml` (default) and `drawable/nxf_duet_mark.xml`
(Sessions) reuse the 24 dp `OVERLAY/drawable-anydpi/nagram_notification.xml`.

Missing APK targets are skipped with a warning. The splash requires all five files.
