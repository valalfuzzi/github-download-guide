"""
GitHub download guide: "how to download this app", with marked-up screenshots.

Give it a GitHub repo that ships a desktop app and it makes three images:

- <lang>-repo-page.png     the repo page: green Code button crossed out, Releases boxed
- <lang>-release-page.png  the latest release: every file faded and struck out except
                           the Mac installer (.dmg) and the Windows installer (.msi/.exe)
- <lang>-closeup.png       a zoom on those two files so the names are readable
- readme.md                the repo's README, to write the "what is it" part from

Release files come from the public GitHub API (no token). Screenshots come from
Firecrawl with page actions: one pass runs a small script that reports where each
element sits, then takes the screenshot, so the marks land on the right pixels.
Screenshots are cached in out/<repo>/.capture/, so a second language is free.

Usage:
    python download_guide.py https://github.com/OWNER/REPO
    python download_guide.py https://github.com/OWNER/REPO --lang es
    python download_guide.py --demo          # offline, fake page, no key needed
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent

# Annotation colors. Change these to match your own brand.
PALETTE = {
    "ink": (20, 17, 16),        # outlines, arrows, label text
    "paper": (244, 242, 235),   # fade over the files to skip
    "yes": (22, 156, 129),      # box around the right file
    "no": (205, 35, 35),        # cross-outs
    "yes_bg": (244, 225, 161),  # label background, "this one"
    "no_bg": (247, 198, 210),   # label background, "not this"
}

# First font found wins. If none exist, Pillow's built-in font is used.
FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",   # macOS
    "/Library/Fonts/Arial Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",                        # Windows
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",  # Linux
]

LABELS = {
    "en": {"mac": "Have a Mac? This one", "win": "Have Windows? This one", "no": "NO",
           "others": "None of these", "source": "NO: that's the code",
           "code": "NO: that's the code", "releases": "YES: go here"},
    "es": {"mac": "¿Tienes Mac? Este", "win": "¿Tienes Windows? Este", "no": "NO",
           "others": "Ninguno de estos", "source": "NO: es el código",
           "code": "NO: es el código", "releases": "SÍ: entra aquí"},
}

NOT_APPLICABLE = {
    "en": "This repo doesn't ship a ready-to-install app for Mac (.dmg) or Windows "
          "(.msi/.exe) in its latest release, so this guide format doesn't apply.",
    "es": "Este repo no trae una app lista para instalar en Mac (.dmg) ni en Windows "
          "(.msi/.exe) en su último release, así que este formato de guía no aplica.",
}

_REPO_RE = re.compile(r"github\.com/([^/\s]+)/([^/\s#?]+)")

# Runs inside the page. Returned as a JSON string: Firecrawl only passes strings back.
_RELEASE_JS = """(() => {
 const r = e => { const b = e.getBoundingClientRect(); return {x: b.left + scrollX, y: b.top + scrollY, w: b.width, h: b.height}; };
 const rows = [...document.querySelectorAll('li')]
   .filter(li => li.querySelector('a[href*="/releases/download/"], a[href*="/archive/"]'))
   .map(li => ({name: li.querySelector('a').innerText.trim(), ...r(li)}));
 return JSON.stringify({rows});
})()"""

_REPO_JS = """(() => {
 const r = e => { const b = e.getBoundingClientRect(); return {x: b.left + scrollX, y: b.top + scrollY, w: b.width, h: b.height}; };
 const code = [...document.querySelectorAll('button')].find(b => b.innerText.trim() === 'Code');
 const h = [...document.querySelectorAll('h2')].find(h => h.innerText.trim().startsWith('Releases'));
 const box = h && (h.closest('.BorderGrid-cell') || h.parentElement);
 return JSON.stringify({code: code ? r(code) : null, releases: box ? r(box) : null});
})()"""


class NotApplicable(Exception):
    """The repo has no release with a Mac or Windows installer."""


def parse_repo(url: str) -> tuple:
    m = _REPO_RE.search(url)
    if not m:
        raise ValueError(f"That doesn't look like a GitHub repo link: {url}")
    return m.group(1), m.group(2).removesuffix(".git")


def load_env(path: Path) -> None:
    """Read KEY=value lines from .env into os.environ (existing values win)."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


# --- choosing the files --------------------------------------------------------

def pick_assets(names: list) -> dict:
    """{"mac": name, "win": name}: the one installer a beginner needs per system.
    Mac: a .dmg, universal first, then Apple silicon. Windows: an installer
    (.msi/.exe), 64-bit Intel first; never portable builds, and ARM or 32-bit
    only if nothing else exists."""
    def best(candidates, prefs):
        for pref in prefs:
            hit = [n for n in candidates if pref(n.lower())]
            if hit:
                return hit[0]
        return candidates[0] if candidates else None

    def x64(n):
        return "x64" in n or "x86_64" in n or "amd64" in n

    dmgs = [n for n in names if n.lower().endswith(".dmg")]
    mac = best(dmgs, [lambda n: "universal" in n, lambda n: "arm64" in n or "aarch64" in n])
    installers = [n for n in names
                  if n.lower().endswith((".msi", ".exe")) and "portable" not in n.lower()]
    win = best(installers, [lambda n: x64(n) and n.endswith(".msi"),
                            x64,
                            lambda n: "arm" not in n and "x86" not in n.replace("x86_64", "")])
    return {"mac": mac, "win": win}


def source_rows(names: list) -> list:
    return [n for n in names if n.startswith("Source code")]


def closeup_segments(rows: list, keep: list, context: int = 1) -> list:
    """Row-index ranges to zoom into: each kept row with `context` rows around it,
    merged when at most one row separates them, so two installers far apart
    become two short crops."""
    idx = sorted(i for i, r in enumerate(rows) if r["name"] in keep)
    segs = []
    for i in idx:
        lo, hi = max(0, i - context), min(len(rows) - 1, i + context)
        if segs and lo <= segs[-1][1] + 2:
            segs[-1] = (segs[-1][0], hi)
        else:
            segs.append((lo, hi))
    return segs


def struck_runs(rows: list, skip: set) -> list:
    """Index ranges of consecutive struck-out rows, longest first."""
    runs, start = [], None
    for i, r in enumerate(rows + [{"name": None}]):
        struck = r["name"] is not None and r["name"] not in skip
        if struck and start is None:
            start = i
        elif not struck and start is not None:
            runs.append((start, i - 1))
            start = None
    return sorted(runs, key=lambda r: r[1] - r[0], reverse=True)


# --- GitHub and Firecrawl ------------------------------------------------------

def _github(path: str, raw: bool = False):
    accept = "application/vnd.github.raw" if raw else "application/vnd.github+json"
    req = urllib.request.Request(f"https://api.github.com/repos/{path}",
                                 headers={"Accept": accept, "User-Agent": "download-guide"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            body = r.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise RuntimeError(f"GitHub answered {e.code} for {path}. "
                           "If it's 403, you hit the hourly limit: try again in an hour.")
    return body if raw else json.loads(body)


def release_assets(owner: str, repo: str) -> list:
    """File names in the latest release, or [] if there is no release."""
    release = _github(f"{owner}/{repo}/releases/latest")
    return [a["name"] for a in (release or {}).get("assets", [])]


def capture(url: str, script: str, full_page: bool, cache: Path, name: str,
            fresh: bool = False) -> tuple:
    """(PIL image, positions dict) from one Firecrawl pass, cached on disk."""
    png, pos_file = cache / f"{name}.png", cache / f"{name}.json"
    if png.exists() and pos_file.exists() and not fresh:
        return Image.open(png).convert("RGB"), json.loads(pos_file.read_text(encoding="utf-8"))
    if not shutil.which("firecrawl"):
        raise RuntimeError("The Firecrawl CLI isn't installed. Run: npm install -g firecrawl-cli")
    cache.mkdir(parents=True, exist_ok=True)
    actions = [{"type": "wait", "milliseconds": 2000},
               {"type": "executeJavascript", "script": script},
               {"type": "screenshot", "fullPage": full_page}]
    actions_file, out = cache / f"{name}-actions.json", cache / f"{name}-firecrawl.json"
    actions_file.write_text(json.dumps(actions), encoding="utf-8")
    run = subprocess.run(["firecrawl", "scrape", url, "--actions-file", str(actions_file),
                          "--json", "-o", str(out)], capture_output=True, text=True)
    if run.returncode != 0 or not out.exists():
        hint = ("" if os.environ.get("FIRECRAWL_API_KEY") else
                " If you haven't connected Firecrawl yet, run `firecrawl login` once, or put your "
                "key in .env (or try --demo, which needs no key).")
        raise RuntimeError(f"Firecrawl couldn't open {url}: "
                           f"{(run.stderr or run.stdout).strip()[-300:]}{hint}")
    data = json.loads(out.read_text(encoding="utf-8"))
    positions = json.loads(data["actions"]["javascriptReturns"][0]["value"])
    urllib.request.urlretrieve(data["actions"]["screenshots"][0], png)
    pos_file.write_text(json.dumps(positions), encoding="utf-8")
    return Image.open(png).convert("RGB"), positions


# --- drawing -------------------------------------------------------------------

def _font(size):
    for path in FONT_CANDIDATES:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size=size)


def tag_width(d, text, size=36):
    return d.textlength(text, font=_font(size)) + 30


def tag(d, x, y, text, bg, size=36):
    """A label with a hard shadow. Returns its width."""
    ink = PALETTE["ink"]
    w, h = tag_width(d, text, size), size + 24
    d.rectangle([x + 7, y + 7, x + w + 7, y + h + 7], fill=ink)
    d.rectangle([x, y, x + w, y + h], fill=bg, outline=ink, width=4)
    d.text((x + 15, y + 9), text, font=_font(size), fill=ink)
    return w


def left_arrow(d, x_from, x_to, y, color=None, width=8):
    color = color or PALETTE["ink"]
    d.line([x_from, y, x_to + 20, y], fill=color, width=width)
    d.polygon([(x_to, y), (x_to + 30, y - 18), (x_to + 30, y + 18)], fill=color)


def _cross_box(d, box, width=6):
    d.rectangle(box, outline=PALETTE["no"], width=width + 2)
    d.line(box, fill=PALETTE["no"], width=width)
    d.line([box[0], box[3], box[2], box[1]], fill=PALETTE["no"], width=width)


def draw_repo_page(img, pos, labels):
    im = img.copy()
    d = ImageDraw.Draw(im)
    if pos.get("code"):
        c = pos["code"]
        box = [c["x"], c["y"], c["x"] + c["w"], c["y"] + c["h"]]
        _cross_box(d, box)
        tag(d, box[2] - tag_width(d, labels["code"], 30), box[3] + 14,
            labels["code"], PALETTE["no_bg"], 30)
    if pos.get("releases"):
        r = pos["releases"]
        d.rectangle([r["x"] - 12, r["y"] - 8, r["x"] + r["w"] + 12, r["y"] + r["h"] + 8],
                    outline=PALETTE["yes"], width=8)
        tag(d, r["x"] - 12, r["y"] + r["h"] + 24, labels["releases"], PALETTE["yes_bg"], 34)
    return im


def spread(ys: list, min_gap: float = 76) -> list:
    """Move label tops apart so none overlap, keeping their order and staying
    as close as possible to where each one wants to be."""
    order = sorted(range(len(ys)), key=lambda i: ys[i])
    out = [float(y) for y in ys]
    for _ in range(50):
        moved = False
        for a, b in zip(order, order[1:]):
            gap = out[b] - out[a]
            if gap < min_gap:
                push = (min_gap - gap) / 2
                out[a] -= push
                out[b] += push
                moved = True
        if not moved:
            break
    return [int(round(y)) for y in out]


def elbow_arrow(d, x_label, x_tip, y_label, y_row, color=None, width=8):
    """Arrow that points at a row even when its label had to move up or down."""
    color = color or PALETTE["ink"]
    knee = x_tip + 55
    d.line([x_label, y_label, knee, y_row], fill=color, width=width)
    left_arrow(d, knee, x_tip, y_row, color=color, width=width)


def _veil(img, boxes, alpha=175):
    base = img.convert("RGBA")
    veil = Image.new("RGBA", base.size, (0, 0, 0, 0))
    vd = ImageDraw.Draw(veil)
    for box in boxes:
        vd.rectangle(box, fill=PALETTE["paper"] + (alpha,))
    return Image.alpha_composite(base, veil).convert("RGB")


def draw_release_page(img, rows, picked, labels):
    keep = {picked["mac"]: "mac", picked["win"]: "win"}
    keep.pop(None, None)
    source = set(source_rows([r["name"] for r in rows]))
    base = _veil(img, [[r["x"], r["y"], r["x"] + r["w"], r["y"] + r["h"]]
                       for r in rows if r["name"] not in keep])
    right = max(r["x"] + r["w"] for r in rows)
    label_x = right + 70
    probe = ImageDraw.Draw(base)
    widest = max(tag_width(probe, labels[k]) for k in ("mac", "win", "others", "source"))
    width = max(base.width, int(label_x + widest + 40))
    im = Image.new("RGB", (width, base.height), (255, 255, 255))
    im.paste(base, (0, 0))
    d = ImageDraw.Draw(im)
    tags = []  # (wanted top, text, background, row y the arrow points at or None, arrow color)
    for r in rows:
        cy = int(r["y"] + r["h"] / 2)
        if r["name"] in keep:
            d.rectangle([r["x"] - 6, r["y"] - 2, r["x"] + r["w"] + 6, r["y"] + r["h"] + 2],
                        outline=PALETTE["yes"], width=8)
            tags.append((cy - 32, labels[keep[r["name"]]], PALETTE["yes_bg"], cy, None))
        else:
            d.line([r["x"] + 30, cy, r["x"] + r["w"] * 0.33, cy], fill=PALETTE["no"], width=5)
    src = [r for r in rows if r["name"] in source]
    if src:
        top, bot = src[0]["y"], src[-1]["y"] + src[-1]["h"]
        d.rectangle([src[0]["x"] - 6, top - 4, right + 6, bot + 4], outline=PALETTE["no"], width=8)
        mid = int((top + bot) / 2)
        tags.append((mid - 32, labels["source"], PALETTE["no_bg"], mid, PALETTE["no"]))
    runs = [run for run in struck_runs(rows, set(keep) | source) if run[1] - run[0] >= 2]
    if runs:
        lo, hi = runs[0]
        top, bot = rows[lo]["y"], rows[hi]["y"] + rows[hi]["h"]
        bx = right + 40
        for seg in ([bx, top, bx, bot], [bx - 25, top, bx, top], [bx - 25, bot, bx, bot]):
            d.line(seg, fill=PALETTE["no"], width=8)
        tags.append((int((top + bot) / 2) - 32, labels["others"], PALETTE["no_bg"], None, None))
    tops = spread([t[0] for t in tags])
    for y, (_, text, bg, row_y, color) in zip(tops, tags):
        if row_y is not None:
            elbow_arrow(d, label_x - 8, right + 12, y + 32, row_y, color=color)
        tag(d, label_x, y, text, bg)
    return im


def draw_closeup(img, rows, picked, labels, zoom=2.0, pad=40, gap=50):
    keep = {picked["mac"]: "mac", picked["win"]: "win"}
    keep.pop(None, None)
    width = int(max(r["w"] for r in rows) * 0.55)
    crops = []
    for lo, hi in closeup_segments(rows, list(keep)):
        x0, y0 = rows[lo]["x"], rows[lo]["y"]
        y1 = rows[hi]["y"] + rows[hi]["h"]
        crop = img.crop((int(x0), int(y0), int(x0 + width), int(y1)))
        crop = _veil(crop, [[0, r["y"] - y0, crop.width, r["y"] - y0 + r["h"]]
                            for r in rows[lo:hi + 1] if r["name"] not in keep], alpha=170)
        crop = crop.resize((int(crop.width * zoom), int(crop.height * zoom)), Image.LANCZOS)
        crops.append((crop, rows[lo:hi + 1], y0))
    cw = max(c.width for c, _, _ in crops)
    probe = ImageDraw.Draw(img)
    label_room = int(max(tag_width(probe, labels[k], 40) for k in keep.values()) + 120)
    height = sum(c.height for c, _, _ in crops) + gap * (len(crops) - 1) + pad * 2 + 10
    im = Image.new("RGB", (cw + pad * 2 + label_room, height), PALETTE["paper"])
    d = ImageDraw.Draw(im)
    y = pad
    for crop, seg_rows, y0 in crops:
        d.rectangle([pad + 10, y + 10, pad + 10 + crop.width, y + 10 + crop.height],
                    fill=PALETTE["ink"])
        im.paste(crop, (pad, y))
        d.rectangle([pad, y, pad + crop.width, y + crop.height], outline=PALETTE["ink"], width=4)
        for r in seg_rows:
            cy = y + int((r["y"] - y0 + r["h"] / 2) * zoom)
            half = int(r["h"] * zoom / 2)
            if r["name"] in keep:
                d.rectangle([pad + 4, cy - half, pad + crop.width - 4, cy + half],
                            outline=PALETTE["yes"], width=10)
                left_arrow(d, pad + crop.width + 70, pad + crop.width + 16, cy, width=10)
                tag(d, pad + crop.width + 80, cy - 34, labels[keep[r["name"]]],
                    PALETTE["yes_bg"], 40)
            else:
                d.line([pad + 60, cy, pad + crop.width - 40, cy], fill=PALETTE["no"], width=7)
                tag(d, pad + crop.width + 80, cy - 26, labels["no"], PALETTE["no_bg"], 28)
        y += crop.height + gap
    return im


# --- fake pages, for --demo and the tests ---------------------------------------

DEMO_ASSETS = [  # invented file names for a made-up app
    "example-app_1.4.0_universal.dmg", "example-app_1.4.0_aarch64.app.tar.gz",
    "example-app_1.4.0_amd64.AppImage", "example-app_1.4.0_amd64.deb",
    "example-app_1.4.0_x64-setup.exe", "example-app_1.4.0_x64_en-US.msi",
    "example-app_1.4.0_arm64-setup.exe", "latest.json",
    "Source code (zip)", "Source code (tar.gz)",
]


def fake_repo_page(width=1280, height=640):
    """A plain drawing shaped like a GitHub repo page, with element positions."""
    im = Image.new("RGB", (width, height), (255, 255, 255))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, width, 64], fill=(246, 248, 250))
    d.text((40, 20), "example-owner / example-app", font=_font(22), fill=(9, 105, 218))
    code = {"x": 760, "y": 110, "w": 100, "h": 36}
    d.rectangle([code["x"], code["y"], code["x"] + code["w"], code["y"] + code["h"]],
                fill=(31, 136, 61))
    d.text((code["x"] + 22, code["y"] + 8), "Code", font=_font(18), fill=(255, 255, 255))
    d.rectangle([40, 170, 860, 600], outline=(208, 215, 222), width=2)
    for i in range(8):
        d.text((60, 190 + i * 48), f"src/file_{i}.py", font=_font(16), fill=(60, 60, 60))
    releases = {"x": 900, "y": 300, "w": 340, "h": 90}
    d.text((releases["x"], releases["y"]), "Releases 12", font=_font(20), fill=(20, 20, 20))
    d.text((releases["x"], releases["y"] + 40), "v1.4.0  Latest", font=_font(16), fill=(26, 127, 55))
    return im, {"code": code, "releases": releases}


def fake_release_page(names=None, width=1280):
    """A plain drawing shaped like a GitHub release page, with one row per file."""
    names = names or DEMO_ASSETS
    row_h, top = 44, 160
    im = Image.new("RGB", (width, top + row_h * len(names) + 60), (255, 255, 255))
    d = ImageDraw.Draw(im)
    d.text((80, 40), "v1.4.0", font=_font(34), fill=(20, 20, 20))
    d.text((80, 110), f"Assets  {len(names)}", font=_font(20), fill=(20, 20, 20))
    rows = []
    for i, name in enumerate(names):
        y = top + i * row_h
        d.rectangle([80, y, 960, y + row_h], outline=(208, 215, 222), width=1)
        d.text((100, y + 12), name, font=_font(17), fill=(9, 105, 218))
        d.text((860, y + 12), "18.2 MB", font=_font(15), fill=(101, 109, 118))
        rows.append({"name": name, "x": 80, "y": y, "w": 880, "h": row_h})
    return im, rows


# --- main ----------------------------------------------------------------------

def render(repo_img, repo_pos, rel_img, rows, picked, lang, out: Path) -> list:
    labels = LABELS[lang]
    files = [out / f"{lang}-repo-page.png", out / f"{lang}-release-page.png",
             out / f"{lang}-closeup.png"]
    draw_repo_page(repo_img, repo_pos, labels).save(files[0])
    draw_release_page(rel_img, rows, picked, labels).save(files[1])
    draw_closeup(rel_img, rows, picked, labels).save(files[2])
    return files


def build(url: str, out: Path, lang: str, fresh: bool = False) -> dict:
    owner, repo = parse_repo(url)
    picked = pick_assets(release_assets(owner, repo))  # checked before spending credits
    if not picked["mac"] and not picked["win"]:
        raise NotApplicable(NOT_APPLICABLE[lang])
    out.mkdir(parents=True, exist_ok=True)
    cache = out / ".capture"
    base = f"https://github.com/{owner}/{repo}"
    repo_img, repo_pos = capture(base, _REPO_JS, False, cache, "repo", fresh)
    rel_img, rel_pos = capture(f"{base}/releases/latest", _RELEASE_JS, True, cache,
                               "release", fresh)
    rows = rel_pos["rows"]
    if not any(r["name"] in picked.values() for r in rows):
        raise RuntimeError("The release page loaded without its file list. Run again with --fresh.")
    files = render(repo_img, repo_pos, rel_img, rows, picked, lang, out)
    (out / "readme.md").write_text(_github(f"{owner}/{repo}/readme", raw=True) or "",
                                   encoding="utf-8")
    return {"repo": f"{owner}/{repo}", "release": f"{base}/releases/latest", **picked,
            "files": [str(f) for f in files] + [str(out / "readme.md")]}


def demo(out: Path, lang: str) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    repo_img, repo_pos = fake_repo_page()
    rel_img, rows = fake_release_page()
    picked = pick_assets(DEMO_ASSETS)
    files = render(repo_img, repo_pos, rel_img, rows, picked, lang, out)
    return {"repo": "example-owner/example-app (made up)", **picked,
            "files": [str(f) for f in files]}


def main():
    parser = argparse.ArgumentParser(description="Marked-up download guide for a GitHub repo")
    parser.add_argument("url", nargs="?", help="GitHub repo link")
    parser.add_argument("--lang", choices=sorted(LABELS), default="en", help="label language")
    parser.add_argument("--out", help="output folder (default: out/<repo>)")
    parser.add_argument("--fresh", action="store_true", help="take new screenshots")
    parser.add_argument("--demo", action="store_true", help="run on a fake page, offline")
    args = parser.parse_args()
    if not args.demo and not args.url:
        parser.error("give a GitHub repo link, or --demo")
    load_env(ROOT / ".env")
    try:
        if args.demo:
            result = demo(Path(args.out or ROOT / "out" / "demo"), args.lang)
        else:
            _, repo = parse_repo(args.url)
            result = build(args.url, Path(args.out or ROOT / "out" / repo), args.lang, args.fresh)
    except NotApplicable as e:
        print(e)
        sys.exit(2)
    except (RuntimeError, ValueError) as e:
        sys.exit(str(e))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
