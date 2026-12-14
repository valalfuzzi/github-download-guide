# /download-guide: a "how to download this app" guide for a GitHub repo

**Input:** `$ARGUMENTS`, a GitHub repo link and optionally `en` or `es` (default `en`). If there's no link, ask for it.

## Step 1: the images

```bash
python download_guide.py "<link>" --lang <en|es>
```

If it prints that the format doesn't apply, stop and say so in plain words: this repo doesn't ship an app that's ready to install on Mac or Windows. If it says the Firecrawl key is missing, point the person to `.env.example` and never ask them to paste the key in the chat.

Open the three PNGs it lists and look at them. If a label covers something important or a mark lands on the wrong row, say so before going on.

## Step 2: the text

Read `out/<repo>/readme.md` and write `out/<repo>/guide-<lang>.md`. Short sentences, no jargon, written for someone who has never used GitHub. In Spanish, use "tú".

```markdown
# <App>: how to download it, step by step

## What is it?
2 or 3 sentences taken from the README: what it does, whether it's free or open source.
**Heads up:** real warnings from the README (beta, Mac only...). Leave out if there are none.

## Step 1: open Releases
Link to the repo. Releases is on the right. Don't click the green Code button.
![Step 1](<lang>-repo-page.png)

## Step 2: download the one for your computer
Mac → the .dmg · Windows → the .msi / .exe (use the real file names the script printed).
![Step 2](<lang>-release-page.png)
Up close, so you can read the name:
![Up close](<lang>-closeup.png)

## Step 3: install it
Mac: open the .dmg, drag the app to Applications. If the Mac blocks it: right-click → Open → Open.
Windows: open the installer and click Next until it's done.
Plus any extra step the README mentions.
```

Everything in "What is it?" comes from the README. Don't invent features, prices or requirements.
