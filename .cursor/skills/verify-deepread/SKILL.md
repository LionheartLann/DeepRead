---
name: verify-deepread
description: Verify DeepRead from a clean ZIP through KOReader, browser and phone pairing, model settings, reading trails, Markdown, Git, the static demo and Docker. Use before shipping or after changes to any of these paths.
---

# Verify DeepRead

Read [the feature map](features/README.md) first. Use a trusted checkout. The primary surface is the KOReader highlight menu. The browser, phone, launcher and notes are separate acceptance surfaces.

## Launch

Run from the repository root with Python 3.9+, Git, /usr/bin/curl, Python Playwright and Chrome. For a portable Chromium setup, run the following in an isolated Python environment.

```sh
python3 -m pip install playwright==1.60.0
python3 -m playwright install chromium
PROOF="$(mktemp -d)/deepread"
python3 -B .cursor/skills/verify-deepread/check.py --channel chromium --out "$PROOF"
```

Use `--channel chrome` for installed Google Chrome. For full coverage on a Mac with local Docker Compose, LuaJIT, an official KOReader app and the Kindle PW2 ZIP, set `KOREADER_APP` to the .app directory and `KOREADER_ZIP` to the v2026.07.1 ZIP. The helper pins the ZIP checksum. Use a fresh output directory per attempt.

```sh
PROOF="$(mktemp -d)/deepread"
python3 -B .cursor/skills/verify-deepread/check.py --out "$PROOF" --channel chrome \
  --reader "$KOREADER_ZIP" --lua "$(command -v luajit)" --emulator "$KOREADER_APP" --docker
```

The helper builds into the private evidence directory, extracts its own archives into a separate temporary directory and starts the packaged Python service with a new SQLite library, empty local notes, one-use login and ephemeral loopback ports. It clears DeepRead settings inherited from your shell. It uses fixed answers at the provider boundary. The UI becomes usable when the doctor passes and the authenticated browser shows the new-highlight form. No real book, access token, model account or existing vault is needed.

## Doctor

The read-only `doctor()` runs automatically before each browser journey. It checks the owned thread, bound loopback addresses, package import path, data and archive roots, health, authenticated config, empty library and exact served HTML, JS and CSS against the checkout. Run the launch command again in a fresh directory if any check fails. Do not probe a user’s server. Inspect the saved result with `cat "$PROOF/en-doctor.json"`. It must list only successful GETs. Failure before that file means the instance was not ready.

## Drive

Start with the full launch command for a release. It runs both Python suites, packaged browser flows in two languages, download validation, file and database checks, and the static demo in five viewports. Optional flags add artifact-level KOReader callbacks, real SDL menus and disposable Compose. The feature files list targeted reruns. For CI use Chromium. Report omitted flags and untested physical hardware separately.

## Evidence

Keep `$PROOF` outside the checkout. Require a zero exit and `result.json`. Compare the before and after PNG and ARIA files, downloaded trail files, read-only SQLite integrity and counts, Markdown digests in the language result files, subprocess logs and Docker proof. Verify successful cleanup independently. The local demo rejects external page requests. The model fixtures do not establish quality or quota. Dynamic extension installation, a physical reader, real cloud credentials, public Pages and live private Git are separate checks. Never infer a pass from a related test.

## Cleanup

Normal and exceptional exits close the exact HTTP servers, browser profiles and temporary databases through context managers. The Compose helper removes only its randomly named project, image, network and volume. It records the project and cleanup result in `docker/docker.json`. If the host was interrupted, inspect that exact project with Docker Compose and confirm ownership before cleaning it. Never terminate by process name. Do not remove results. After teardown run `test -s "$PROOF/result.json" && test -s "$PROOF/en-branches.png" && cat "$PROOF/result.json"`.

## Helpers

`check.py` is the executable entry point above. It refuses to overwrite evidence or run with assertions disabled. The standalone executable Docker helper runs as `python3 -B -m verify.docker --server "$PROOF/packages/DeepRead-Server.zip" --out "$PROOF/docker-rerun"`. Only pass an archive built from this checkout.
