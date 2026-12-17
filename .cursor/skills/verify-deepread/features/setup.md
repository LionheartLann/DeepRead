# Install and pair

Start a library, connect an answer model and give a phone or KOReader access without exposing settings.

## Sub-features

- `setup-local` starts the Mac command or native server.
- `setup-admin` tests a provider and issues a one-time code.
- `setup-compose` restarts a non-root container with a persistent library.

## How to get to it (user POV)

Open Start DeepRead.command or run Docker Compose. In Settings choose a model, save, test and create a pairing code. Use the code in KOReader or a phone browser.

## Driving it with check.py

Preconditions:

- Use a new proof directory. For Compose use a local daemon and the full command with `--docker`.
- **Authenticate.** Run `python3 -B -m unittest verify.quality.test_setup verify.quality.test_reader_listener`. Require one-use tickets, rejection of admin access on reader ports and one-time pairing.
- **Choose a provider.** Run `python3 -B -m verify.web.browser --screenshots "$PROOF/settings"`. The browser chooses Ollama at `#provider`, saves, tests via `#test`, and sees a fixture result without creating a note. It pairs a phone via `#pair`.
- **Restart.** Run `python3 -B -m verify.docker --server "$PROOF/packages/DeepRead-Server.zip" --out "$PROOF/restart"`. Read docker.json for nonzero uid, two turns, stable digest, reader isolation and cleanup.
- **Check native startup.** In a disposable desktop profile, from the extracted DeepRead folder run `./Start\ DeepRead.command --data-dir "$(mktemp -d)"` only on an isolated network with 8765 and 8766 free. Require automatic browser login. Stop that terminal with Ctrl-C.

## Gotchas

The application-level test starts the Python service directly. Finder quarantine, missing Python, GUI launch and real provider logins need separate checks. A model diagnostic may cost money. Never use personal credentials for a fixture.
