[![Stable](https://img.shields.io/github/v/release/vaas1k/NagramXF-Stealth?label=stable&display_name=release)](../../releases/latest)
[![Canary](https://img.shields.io/github/v/release/vaas1k/NagramXF-Stealth?include_prereleases&display_name=release&label=canary)](../../releases)
[![Last build](https://img.shields.io/github/release-date-pre/vaas1k/NagramXF-Stealth?label=last%20build)](../../releases)

# NagramXF-Stealth

An automated patcher that applies stock Telegram branding and a dedicated package ID (`fork.vaas1k.nagramx`) to upstream [NagramXF](https://github.com/Keeperorowner/NagramXF) **Canary** (`plugin` + `normal`) and **Stable** releases.

Based on [BercX/NagramXF-Stealth](https://github.com/BercX/NagramXF-Stealth) (GPL-3.0).

## Installation and updates

> [!IMPORTANT]
> This build uses package ID `fork.vaas1k.nagramx` and its own signing key, so it installs **side-by-side** with both stock Telegram (`org.telegram.messenger`) and the original NagramXF (`fork.risin42.nagramx`). The built-in updater won't work because it fetches upstream APKs signed with a different key.

**Option 1 (recommended).** Install [Obtainium](https://github.com/ImranR98/Obtainium) and add one of the builds below:

| Build | What you get | Install |
|-------|--------------|---------|
| **Canary Plugin** | Latest `canary` branch with Python/Chaquopy plugins (`armeabi-v7a`, `arm64-v8a`) | <a href="https://apps.obtainium.imranr.dev/redirect.html?r=obtainium%3A%2F%2Fapp%2F%257B%2522id%2522%253A%2522fork.vaas1k.nagramx%2522%252C%2522url%2522%253A%2522https%253A%252F%252Fgithub.com%252Fvaas1k%252FNagramXF-Stealth%2522%252C%2522author%2522%253A%2522vaas1k%2522%252C%2522name%2522%253A%2522NagramXF-Stealth%2520%2528Canary%2520Plugin%2529%2522%252C%2522additionalSettings%2522%253A%2522%257B%255C%2522apkFilterRegEx%255C%2522%253A%255C%2522.%252A-plugin-.%252A-stealth%255B.%255Dapk%2524%255C%2522%252C%255C%2522invertAPKFilter%255C%2522%253Afalse%252C%255C%2522autoApkFilterByArch%255C%2522%253Atrue%252C%255C%2522appName%255C%2522%253A%255C%2522NagramXF-Stealth%2520%2528Canary%2520Plugin%2529%255C%2522%252C%255C%2522appAuthor%255C%2522%253A%255C%2522vaas1k%255C%2522%252C%255C%2522includePrereleases%255C%2522%253Atrue%257D%2522%257D"><img src="https://raw.githubusercontent.com/ImranR98/Obtainium/main/assets/graphics/badge_obtainium.png" alt="Get Canary Plugin on Obtainium" height="44"></a> |
| **Canary Normal** | Latest `canary` branch without plugins (`armeabi-v7a`, `arm64-v8a`, `x86`, `x86_64`) | <a href="https://apps.obtainium.imranr.dev/redirect.html?r=obtainium%3A%2F%2Fapp%2F%257B%2522id%2522%253A%2522fork.vaas1k.nagramx%2522%252C%2522url%2522%253A%2522https%253A%252F%252Fgithub.com%252Fvaas1k%252FNagramXF-Stealth%2522%252C%2522author%2522%253A%2522vaas1k%2522%252C%2522name%2522%253A%2522NagramXF-Stealth%2520%2528Canary%2520Normal%2529%2522%252C%2522additionalSettings%2522%253A%2522%257B%255C%2522apkFilterRegEx%255C%2522%253A%255C%2522.%252A-normal-.%252A-stealth%255B.%255Dapk%2524%255C%2522%252C%255C%2522invertAPKFilter%255C%2522%253Afalse%252C%255C%2522autoApkFilterByArch%255C%2522%253Atrue%252C%255C%2522appName%255C%2522%253A%255C%2522NagramXF-Stealth%2520%2528Canary%2520Normal%2529%255C%2522%252C%255C%2522appAuthor%255C%2522%253A%255C%2522vaas1k%255C%2522%252C%255C%2522includePrereleases%255C%2522%253Atrue%257D%2522%257D"><img src="https://raw.githubusercontent.com/ImranR98/Obtainium/main/assets/graphics/badge_obtainium.png" alt="Get Canary Normal on Obtainium" height="44"></a> |
| **Stable** | Upstream GitHub releases | <a href="https://apps.obtainium.imranr.dev/redirect.html?r=obtainium%3A%2F%2Fapp%2F%257B%2522id%2522%253A%2522fork.vaas1k.nagramx%2522%252C%2522url%2522%253A%2522https%253A%252F%252Fgithub.com%252Fvaas1k%252FNagramXF-Stealth%2522%252C%2522author%2522%253A%2522vaas1k%2522%252C%2522name%2522%253A%2522NagramXF-Stealth%2522%252C%2522additionalSettings%2522%253A%2522%257B%255C%2522apkFilterRegEx%255C%2522%253A%255C%2522.%252A%255B.%255Dapk%2524%255C%2522%252C%255C%2522invertAPKFilter%255C%2522%253Afalse%252C%255C%2522autoApkFilterByArch%255C%2522%253Atrue%252C%255C%2522appName%255C%2522%253A%255C%2522NagramXF-Stealth%255C%2522%252C%255C%2522appAuthor%255C%2522%253A%255C%2522vaas1k%255C%2522%257D%2522%257D"><img src="https://raw.githubusercontent.com/ImranR98/Obtainium/main/assets/graphics/badge_obtainium.png" alt="Get Stable on Obtainium" height="44"></a> |

**Option 2.** Download the APK from the [Releases](../../releases) page and install it manually.

<details>
<summary>How to preserve settings when migrating</summary>

**Before uninstalling (export):**
1. Go to **Settings → N-Settings → Export Settings**. The settings file will be sent to your **Saved Messages**.

**After installing (import):**
1. Log in to your account.
2. Open **Saved Messages** and tap the previously exported settings file.

> Alternatively, use cloud sync: **Settings → N-Settings → Cloud Settings** (icon in the top right corner).

</details>

<details>
<summary>How to disable update notifications</summary>

The built-in updater queries the upstream NagramXF repository, so its update prompts will never match this build's signature. To silence them:

1. Go to **Settings → About → Check for Updates**.
2. Tap **Update Channel** and select **OFF**.

</details>

## What's changed

- **App name and strings** - app name, menu items and other strings containing "Nagram" renamed to look like stock Telegram
- **Package ID** - renamed from `fork.risin42.nagramx` to `fork.vaas1k.nagramx`
- **Icons** - launcher and notification icons replaced with stock Telegram
- **Camera placeholder** - replaced with a plain one in the chat send preview

## Local build (macOS / Linux)

Requires `apktool`, `java`, `python3`, `gh`, and a signing keystore in `.keystore/release.keystore` (+ `.keystore/password.txt`):

```shell
./scripts/build_local.sh --canary
# or patch local APK(s):
./scripts/build_local.sh path/to/apks
```

Signed APKs and patch diffs are written to `dist/`.

## GitHub Actions setup

Repository secrets required for CI:

- `KEYSTORE_BASE64` — base64-encoded `.keystore/release.keystore`
- `KEYSTORE_PASSWORD` — keystore and `release` key password
- `UPSTREAM_TOKEN` — read-only PAT (required by `build-canary.yml` to download GitHub Actions artifacts from `Keeperorowner/NagramXF`)
- `TELEGRAM_BOT_TOKEN` & `TELEGRAM_CHAT_ID` — optional Telegram bot credentials for build status notifications (`✅` on release, `🚩` on failure)

## Security

- **Fully automated builds** - every APK is built by GitHub Actions on GitHub-hosted runners. The full pipeline is defined in [`build.yml`](.github/workflows/build.yml), [`build-canary.yml`](.github/workflows/build-canary.yml), and [`patch_apk.py`](scripts/patch_apk.py).
- **SHA-256 checksums** - each run publishes the APK checksum in the job summary.
- **Auditable patches** - each run publishes a full diff of the decompiled APK (before vs after patching) in the job summary.
- **[Immutable releases](https://docs.github.com/en/code-security/concepts/supply-chain-security/immutable-releases)** - published releases cannot be altered or replaced.
- **Build attestations** - each release includes [Sigstore](https://www.sigstore.dev/) provenance attestations:
  ```shell
  gh attestation verify <file>.apk --repo vaas1k/NagramXF-Stealth
  ```

## Credits & Disclaimer

- Upstream client: [Keeperorowner/NagramXF](https://github.com/Keeperorowner/NagramXF)
- Original stealth patcher: [BercX/NagramXF-Stealth](https://github.com/BercX/NagramXF-Stealth)

This is a hobby project with no guarantees of timely updates or support. If you experience a bug, try reproducing it with the original NagramXF first.
