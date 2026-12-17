# Browser and phone

Start from text or a clipping and continue the same conversation on a paired phone.

## Sub-features

- `library-new` accepts a passage and a selected reading mode.
- `library-import` reviews a single Kindle clipping or extension selection.
- `library-phone` replies to a chosen parent on a second device.

## How to get to it (user POV)

Open Library → New highlight. Paste text, open an extension selection or choose Import Kindle My Clippings.txt. Select one entry and ask. Pair the phone in Settings and tap Reply here on an older answer.

## Driving it with Playwright

Preconditions:

- Install Playwright and Chrome or use the Chromium option. No reader is required.
- **Start and branch.** Run `python3 -B -m verify.web.browser --screenshots "$PROOF/library"`. It reviews the extension handoff at `#quote`, sets History, clicks `#begin` and asks two different suggested questions. Compare en-before.png and en-branches.png.
- **Use the phone.** The same run pairs via `#credential`, replies via `#send` and waits for the desktop to show the new question under the same root. Settings must hide admin fields.
- **Import.** The harness supplies a synthetic file to `#file`, chooses one item in `#choices` and fills `#first`. Require only the selected passage in the second book. Check both language summaries and ARIA evidence.

## Gotchas

The browser harness verifies the extension fragment handoff. To verify browser installation separately, load the unpacked extension in a clean Chromium profile, select a synthetic paragraph and use Open selection in DeepRead with local port 8765 free. No question should be submitted before confirmation.
