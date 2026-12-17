# Try the demo

Explore the sample book, ask scripted questions and save a local Markdown copy without signing in.

## Sub-features

- `demo-language` switches between English and Chinese.
- `demo-branch` revisits a previous answer and takes a second path.
- `demo-export` includes a typed note in the download and clears it on reset.

## How to get to it (user POV)

Open the Demo link from either README. Tap the highlight or Explain this. Choose two questions, go back and try another. Open Markdown, edit My notes, download, change language and start over.

## Driving it with Playwright

Preconditions:

- Use Chrome with Playwright and a new output directory. Local tests serve only the docs tree.
- **Run locally.** Run `python3 -B -m verify.web.demo --out "$PROOF/demo-repeat"`. Require ten passes covering five viewport widths in both languages. Check the before, explanation, third-turn and Markdown captures.
- **Test the published site.** Run `python3 -B -m verify.web.demo --published --out "$PROOF/online"` once the public URL is live. Require no unexpected external requests, eight different first branches and downloaded text identical to the preview.

## Gotchas

The public walkthrough uses a fixed story and answers. It cannot prove a model connection. GitHub Pages deployment and browser access are required for the online check.
