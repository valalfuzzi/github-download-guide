[Español](README.es.md) · **English**

![github-download-guide](assets/banner-en.png)

# GitHub Download Guide

Turns a GitHub repo that ships a desktop app into marked-up screenshots that show a beginner exactly which file to download.

## The problem it solves

You share a free app that lives on GitHub, and people get lost. They click the green **Code** button, download the source code, and can't open it. Or they land on a release with twelve files and don't know which one is theirs. Explaining it with screenshots by hand takes a while, and you have to redo it for every app.

## How to install it

You need Python 3.9 or newer and Node.js.

1. Download this repo and open a terminal in its folder.
2. Install what it needs:
   ```bash
   pip install -r requirements.txt
   npm install -g firecrawl-cli
   ```
3. Connect [Firecrawl](https://www.firecrawl.dev) once with `firecrawl login`. Or copy `.env.example` to a new file called `.env` and paste your key after `FIRECRAWL_API_KEY=`.

**You'll know it worked when** `python download_guide.py --demo` makes three images in `out/demo/`. The demo uses a fake page, so it needs no key.

## How to use it

```bash
python download_guide.py https://github.com/OWNER/REPO            # labels in English
python download_guide.py https://github.com/OWNER/REPO --lang es  # labels in Spanish
```

You get three images in `out/<repo>/` (starting with `en-` or `es-`), plus the repo's README so you can write the "what is it" part:

- `en-repo-page.png`: the green **Code** button crossed out and **Releases** boxed.
- `en-release-page.png`: every file in the latest release faded and struck out, except the Mac installer (.dmg) and the Windows installer (.msi or .exe), labelled "Have a Mac? This one" and "Have Windows? This one".
- `en-closeup.png`: a zoom on those two files so the names are easy to read.

If the repo has no release with a Mac or Windows installer, it tells you the format doesn't apply and stops before taking any screenshots.

If you use [Claude Code](https://claude.com/claude-code), run `/download-guide <link>` and it also writes the step-by-step guide text from the repo's README.

To use your own colors, change `PALETTE` at the top of `download_guide.py`.

## See it in action

![A release page with the Mac and Windows installers boxed and every other file crossed out](assets/example.png)

*Made with `--demo` on a fake page. The app and file names are invented.*

**It's safe because** it only reads public GitHub pages and writes images to the `out/` folder on your computer. It doesn't log in anywhere, post anything, or touch your files. Your Firecrawl key stays in the Firecrawl login or in `.env`, never in the code. Each repo costs two Firecrawl scrapes, and a second language reuses them.

<details>
<summary>Technical background</summary>

- **Stack:** Python 3.9+, Pillow, the Firecrawl CLI.
- **How it works:** the public GitHub API lists the latest release's files and picks one installer per system (Mac: universal .dmg, then Apple silicon; Windows: x64 .msi, then x64 .exe; never portable, ARM or 32-bit unless that's all there is). Then Firecrawl opens the repo page and the release page, runs a small script that reports where each button and file row sits, and takes the screenshot. Pillow draws on those exact positions.
- **Cache:** screenshots and positions are saved in `out/<repo>/.capture/`. Use `--fresh` to take new ones.
- **Limitations:** it reads the latest full release, so a repo with only pre-releases counts as "no release". If GitHub changes its page layout, the position script may need an update. The GitHub API allows 60 requests an hour without a token; each run uses two.
- **Tests:** `python -m unittest discover -s tests` (offline, draws its own test images).

</details>

## Questions

- Shared as-is: open an issue and I'll look when I can.
- MIT license.

## More tools like this

I publish free tools like this one in my newsletter, [Val en Nerd Heart](https://valatnerdheart.substack.com) (in Spanish).

## Who made it

Me, [Valeria Alfuzzi](https://www.valeriaalfuzzi.com), a Notion consultant and AI systems architect at [Nerd Heart](https://nerdheart.net). If you want something like this for your business, or have an idea to make it better, email me at [team@nerdheart.net](mailto:team@nerdheart.net) or visit [valeriaalfuzzi.com](https://www.valeriaalfuzzi.com).
