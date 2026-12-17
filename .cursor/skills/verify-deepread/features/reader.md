# Read with KOReader

A reader can ask without typing, go back to the book, see an answer and branch twice.

## Sub-features

- `reader-select` explains a selection or accepts a custom first question.
- `reader-resume` restores a saved highlight or top-menu conversation.
- `reader-offline` retries without duplicate answers.

## How to get to it (user POV)

Select text in an EPUB or selectable PDF. Tap Explain or Ask DeepRead. Pair on first use. Return to the page, open the book menu, resume and tap Follow-ups twice. Select the saved highlight to reopen the same conversation.

## Driving it with LuaJIT and SDL

Preconditions:

- Run the full command with the verified Kindle ZIP, LuaJIT and official macOS app. The sample EPUBs ship with the build.
- **Exercise callbacks.** Inspect `cat "$PROOF/reader.log"`. Require EPUB and PDF in both languages, four linked turns and a distinct custom first question. The harness drops a response, resumes offline and verifies one copy of each answer.
- **Exercise native menus.** Inspect `cat "$PROOF/sdl-en.log" "$PROOF/sdl-zh.log"`. Open highlight-menu.png, answer-ready.png, first-answer.png, followup.png and third-answer.png from both folders. Run `cmp "$PROOF/sdl-en/reading.png" "$PROOF/sdl-en/back-to-book.png"` and repeat in sdl-zh.
- **Repeat a failed native flow.** Use [the SDL commands](../../../../verify/reader/emulator.md) with a fresh output folder and fixture mode.

## Gotchas

Only the SDL run exercises the native renderer and sockets. Physical touch, Wi-Fi sleep, certificates, ink refresh, Kobo and Android require devices. Do not replace a missing device result with an emulator pass.
