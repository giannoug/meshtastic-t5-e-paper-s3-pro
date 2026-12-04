#!/usr/bin/env python3
"""Static checks for the melani site. Run from anywhere: python3 tools/check_site.py

Prints FAIL lines and a summary; exits 0 when every check passes, 1 otherwise. Stdlib only.
"""

import re
import struct
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE_URL = "https://giannoug.github.io/meshtastic-t5-e-paper-s3-pro/"
REPO_URL = "https://github.com/giannoug/meshtastic-t5-e-paper-s3-pro"
ALLOWED_LINKS = (REPO_URL, "https://flasher.meshtastic.org", "https://github.com/giannoug", "https://m-powered.gr/")
RELEASE_VERSION = "2.8.3.f07180b-mel"  # long version of the published release the page names as its example
PRERELEASE = "2.8.4-melani"  # the one GitHub pre-release the page may name as such

GALLERY = ["home", "nodes", "nodedetail", "messages", "convo-ch0", "convo-dm", "compose-reply",
           "compose-picker", "map", "map-focus", "apps", "apps-trace", "apps-trace-pick", "apps-rf",
           "menu", "menu-RADIO", "menu-region-picker", "lock-asleep", "pairing-card",
           "battery-low", "terminal-off"]

FONTS = ["archivo-latin-400-normal.woff2", "archivo-latin-600-normal.woff2", "archivo-latin-800-normal.woff2",
         "ibm-plex-mono-latin-400-normal.woff2", "ibm-plex-mono-latin-600-normal.woff2",
         "OFL-Archivo.txt", "OFL-IBMPlexMono.txt"]

REQUIRED_COPY = [
    "melani is an unofficial community build. It is not affiliated with, endorsed by, or supported by Meshtastic LLC or LilyGo.",
    "Meshtastic® is a registered trademark of Meshtastic LLC.",
    "I built melani to see how far Claude Design and an agentic coding workflow could take a real piece of firmware. "
    "Stock InkHUD leaves most of the T5's big e-paper screen empty, which made it a good candidate: there was room "
    "to fill, and every screen here is the result.",
    "Rendered from the firmware itself by its host test suite. The demo mesh is fictional.",
    "flasher.meshtastic.org",
    "Full Erase",
    "LilyGo T5 E-paper S3 Pro V2",
    "firmware-t5s3_epaper_inkhud-<ver>.bin",
    "./device-install.sh -p /dev/ttyACM0 -f firmware-t5s3_epaper_inkhud-<ver>.factory.bin",
    "device-install.bat -p COM3 -f firmware-t5s3_epaper_inkhud-<ver>.factory.bin",
    "./device-update.sh -p /dev/ttyACM0 -f firmware-t5s3_epaper_inkhud-<ver>.bin",
    f"e.g. {RELEASE_VERSION}",
    "From any other firmware, use the clean install from a computer.",
    "Prompted by @giannoug in Greece, debugged in Meshtastic Greece Network.",
]

FORBIDDEN_COPY = [r"x{7}-mel", r"\btiles?\b", r"\bjq\b", r"\besptool\b", r"\bpython\b", r"— giannoug",
                  r"(?<!un)official build", r"not yet checked"]


class Page(HTMLParser):
    """Collects every start tag (name, attrs), the visible text, and the text under id=flasher."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags = []
        self.text = []
        self.skip = 0          # inside <script>/<style>/<head>-only text
        self.flasher_depth = 0  # >0 while inside the element with id="flasher"
        self.flasher_text = []
        self.stack = []

    def handle_starttag(self, tag, attrs):
        a = {k: (v if v is not None else "") for k, v in attrs}
        self.tags.append((tag, a))
        if tag in ("script", "style", "title"):
            self.skip += 1
        if tag in ("br", "img", "meta", "link", "source", "input", "hr", "wbr"):
            return
        self.stack.append(tag)
        if self.flasher_depth:
            self.flasher_depth += 1
        elif a.get("id") == "flasher":
            self.flasher_depth = 1

    def handle_endtag(self, tag):
        if tag in ("script", "style", "title"):
            self.skip = max(0, self.skip - 1)
        if self.stack and tag in self.stack:
            while self.stack:
                popped = self.stack.pop()
                if self.flasher_depth:
                    self.flasher_depth -= 1
                if popped == tag:
                    break

    def handle_data(self, data):
        if self.skip:
            return
        self.text.append(data)
        if self.flasher_depth:
            self.flasher_text.append(data)


def norm(s):
    # Text chunks are joined with spaces, so "<a>link</a>." would read "link ."; pull trailing punctuation back.
    return re.sub(r"\s+([.,;:!?])(?=\s|$)", r"\1", re.sub(r"\s+", " ", s)).strip()


def load_page():
    p = ROOT / "index.html"
    page = Page()
    if p.exists():
        page.feed(p.read_text(encoding="utf-8"))
    page.visible = norm(" ".join(page.text))
    page.flasher = norm(" ".join(page.flasher_text))
    return page


def css_text():
    p = ROOT / "style.css"
    return p.read_text(encoding="utf-8") if p.exists() else ""


def png_size(path):
    with open(path, "rb") as f:
        head = f.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return struct.unpack(">II", head[16:24])


def srcset_urls(value):
    return [part.strip().split()[0] for part in value.split(",") if part.strip()]


def local_refs(page):
    refs = []
    for tag, a in page.tags:
        for key in ("src", "href"):
            if key in a and not (tag == "meta"):
                refs.append((tag, a[key]))
        if "srcset" in a:
            refs += [(tag, u) for u in srcset_urls(a["srcset"])]
    return refs


def is_local(url):
    return not re.match(r"^[a-z]+:", url) and not url.startswith("#") and not url.startswith("//")


def referenced(page, path):
    return any(u.split("#")[0] == path for _, u in local_refs(page))


# ---------------------------------------------------------------- checks

def check_required_files(page):
    need = [".nojekyll", "index.html", "style.css", "site.js", "favicon.svg", "og.png"]
    need += ["fonts/" + f for f in FONTS]
    return [f"missing {f}" for f in need if not (ROOT / f).exists()]


def check_local_refs_resolve(page):
    fails = []
    for tag, url in local_refs(page):
        if is_local(url) and not (ROOT / url.split("#")[0].split("?")[0]).exists():
            fails.append(f"<{tag}> -> {url} does not exist")
    for url in re.findall(r"url\(\s*['\"]?([^'\")]+)['\"]?\s*\)", css_text()):
        if is_local(url) and not (ROOT / url).exists():
            fails.append(f"style.css url({url}) does not exist")
    return fails


def check_no_external_loads(page):
    fails = []
    for tag, a in page.tags:
        loads = []
        if "src" in a:
            loads.append(a["src"])
        if "srcset" in a:
            loads += srcset_urls(a["srcset"])
        if tag == "link" and "href" in a:
            rel = a.get("rel", "").lower()
            if any(r in rel for r in ("stylesheet", "preload", "icon", "modulepreload", "preconnect")):
                loads.append(a["href"])
        fails += [f"<{tag}> loads {u}" for u in loads if re.match(r"^(https?:)?//", u)]
    css = css_text()
    fails += [f"style.css loads {u}" for u in re.findall(r"url\(\s*['\"]?((?:https?:)?//[^'\")]+)", css)]
    fails += [f"style.css @import {u}" for u in re.findall(r"@import\s+(?:url\()?['\"]?([^'\";)]+)", css)]
    return fails


def allowed_link(href):
    """An allowed URL itself, or a path, query or fragment under it - never a longer host or name."""
    return any(href == u or href.startswith(u.rstrip("/") + c) for u in ALLOWED_LINKS for c in "/?#")


def check_outbound_links(page):
    fails = []
    for tag, a in page.tags:
        href = a.get("href", "")
        if tag == "a" and re.match(r"^https?://", href):
            if not allowed_link(href):
                fails.append(f"link not allowed: {href}")
            if "/releases/download/" in href:
                fails.append(f"direct release asset link: {href}")
    return fails


def check_images(page):
    fails = []
    imgs = [a for tag, a in page.tags if tag == "img"]
    if not imgs:
        fails.append("no <img> on the page")
    for a in imgs:
        name = a.get("src", "?")
        if not a.get("alt", "").strip():
            fails.append(f"{name}: empty alt")
        if not (a.get("width", "").isdigit() and a.get("height", "").isdigit()):
            fails.append(f"{name}: width/height missing")
    return fails


def check_gallery(page):
    fails = []
    for s in GALLERY:
        for mode, size in (("carry", (508, 928)), ("console", (928, 508))):
            rel = f"screens/{s}-{mode}.png"
            p = ROOT / rel
            if not p.exists():
                fails.append(f"missing {rel}")
                continue
            if png_size(p) != size:
                fails.append(f"{rel} is {png_size(p)}, want {size}")
            if not referenced(page, rel):
                fails.append(f"{rel} not referenced from index.html")
    return fails


def check_hero(page):
    fails = []
    for mode in ("carry", "console"):
        for rel in (f"device/hero-{mode}-1000.webp", f"device/hero-{mode}-1600.webp", f"device/hero-{mode}-1000.png"):
            if not (ROOT / rel).exists():
                fails.append(f"missing {rel}")
            elif not referenced(page, rel):
                fails.append(f"{rel} not referenced from index.html")
    return fails


def check_og(page):
    metas = {}
    for tag, a in page.tags:
        if tag == "meta":
            key = a.get("property") or a.get("name")
            if key:
                metas[key] = a.get("content", "")
    want = {"og:type": "website", "og:url": SITE_URL, "og:image": SITE_URL + "og.png",
            "twitter:card": "summary_large_image"}
    fails = [f"meta {k} = {metas.get(k)!r}, want {v!r}" for k, v in want.items() if metas.get(k) != v]
    fails += [f"meta {k} missing" for k in ("og:title", "og:description", "description") if not metas.get(k)]
    if not any(t == "link" and "icon" in a.get("rel", "") and a.get("href") == "favicon.svg" for t, a in page.tags):
        fails.append('<link rel="icon" href="favicon.svg"> missing')
    og = ROOT / "og.png"
    if not og.exists():
        fails.append("og.png missing")
    elif png_size(og) != (1200, 630):
        fails.append(f"og.png is {png_size(og)}, want (1200, 630)")
    return fails


def check_required_copy(page):
    fails = [f"missing text: {s[:70]}" for s in REQUIRED_COPY if norm(s) not in page.visible]
    releases = REPO_URL + "/releases"
    if not any(t == "a" and a.get("href", "").rstrip("/") == releases for t, a in page.tags):
        fails.append(f"no <a href> to {releases}")
    return fails


def check_forbidden_copy(page):
    return [f"forbidden text /{rx}/" for rx in FORBIDDEN_COPY if re.search(rx, page.visible, re.IGNORECASE)]


def check_flasher_file(page):
    t = page.flasher
    if not t:
        return ['no element with id="flasher"']
    fails = []
    if ".bin" not in t:
        fails.append("flasher text does not name the .bin")
    # The web flasher offers no Full Erase for a single .bin upload (and its clean install of an uploaded
    # file is unreliable), so the browser route keeps settings and points to the app's Factory reset instead.
    if "settings stay" not in t:
        fails.append("flasher text does not say settings stay")
    if not re.search(r"Factory reset\b.*\bMeshtastic app", t):
        fails.append("flasher text does not say how to remove settings (Factory reset in the Meshtastic app)")
    if re.search(r"\b(turn|switch|set|leave|toggle|enable|disable|tick|untick|check|uncheck)\b[^.]{0,40}\bFull Erase\b"
                 r"|\bFull Erase\b[^.]{0,40}\b(on|off|enabled|disabled|ticked|checked)\b", t, re.IGNORECASE):
        fails.append("flasher text tells you to set Full Erase, which the flasher does not offer for a .bin")
    for bad in (".factory.bin", ".zip"):
        if bad in t:
            fails.append(f"flasher text mentions {bad}")
    return fails


def check_switch(page):
    fails = []
    groups = [a for t, a in page.tags if "mode-switch" in a.get("class", "").split()]
    if len(groups) != 2:
        fails.append(f"{len(groups)} .mode-switch groups, want 2")
    scopes = sorted(a.get("data-scope", "") for a in groups)
    if scopes != ["hero", "screens"]:
        fails.append(f".mode-switch data-scope {scopes}, want one hero and one screens (independent switches)")
    buttons = [a for t, a in page.tags if t == "button" and "data-set-mode" in a]
    modes = sorted(a["data-set-mode"] for a in buttons)
    if modes != ["carry", "carry", "console", "console"]:
        fails.append(f"switch buttons {modes}, want two carry + two console")
    for a in buttons:
        if a.get("type") != "button" or a.get("aria-pressed") not in ("true", "false"):
            fails.append(f"button {a.get('data-set-mode')}: needs type=button and aria-pressed")
    if not any(t == "script" and a.get("src") == "site.js" and "defer" in a for t, a in page.tags):
        fails.append('<script src="site.js" defer> missing')
    return fails


def check_head_restores_mode(page):
    """An inline <head> script must apply each saved CONSOLE choice before first paint (no CARRY flash)."""
    html = (ROOT / "index.html").read_text(encoding="utf-8") if (ROOT / "index.html").exists() else ""
    head = html.split("</head>")[0]
    inline = re.findall(r"<script>(.*?)</script>", head, re.S)
    def restores(s):
        return (all(w in s for w in ("melani-hero-mode", "melani-screens-mode", "try", "dataset"))
                and re.search(r'\.hero\s*=\s*"console"', s) and re.search(r'\.screens\s*=\s*"console"', s))
    if not any(restores(s) for s in inline):
        return ["no inline <head> script restoring the hero and screens modes (in try/catch) before first paint"]
    return []


def check_motion(page):
    """Switching layouts fades instead of snapping; anchor links scroll smoothly; both respect reduced motion."""
    css, js = css_text(), (ROOT / "site.js").read_text(encoding="utf-8") if (ROOT / "site.js").exists() else ""
    fails = []
    m = re.search(r"@media\s*\(prefers-reduced-motion:\s*no-preference\)\s*\{(.*?)\n\}", css, re.S)
    block = m.group(1) if m else ""
    if not re.search(r"html\s*\{[^}]*scroll-behavior:\s*smooth", block):
        fails.append("no html { scroll-behavior: smooth } inside @media (prefers-reduced-motion: no-preference)")
    if not re.search(r"\.is-fading\s*\{[^}]*opacity:\s*0", css):
        fails.append("no .is-fading { opacity: 0 } rule")
    if not re.search(r"transition:[^;]*opacity", block):
        fails.append("no opacity transition inside the no-preference media block")
    if "is-fading" not in js or "prefers-reduced-motion" not in js:
        fails.append("site.js does not fade (is-fading) or ignores prefers-reduced-motion")
    return fails


def check_commands_wrap(page):
    """Install commands wrap on phones instead of being clipped without a cue."""
    m = re.search(r"(?m)^pre\s*\{([^}]*)\}", css_text())
    if not m or not re.search(r"white-space:\s*pre-wrap", m.group(1)):
        return ["style.css pre {} does not set white-space: pre-wrap"]
    return []


def check_colophon(page):
    """The footer credit is set as a colophon: a centred, upper-case line between two rules."""
    fails = []
    if not any(t == "p" and "colophon" in a.get("class", "").split() for t, a in page.tags):
        fails.append('no <p class="colophon"> in index.html')
    m = re.search(r"(?m)^\.colophon\s*\{([^}]*)\}", css_text())
    rule = m.group(1) if m else ""
    for want in (r"text-align:\s*center", r"text-transform:\s*uppercase", r"border-top:", r"border-bottom:"):
        if not re.search(want, rule):
            fails.append(f"style.css .colophon {{}} lacks {want.replace(chr(92) + 's*', ' ')}")
    return fails


def check_no_status_section(page):
    """The page is a presentation: no Status section and no nav link to one."""
    fails = [f"<{t}> has id=status" for t, a in page.tags if a.get("id") == "status"]
    fails += [f"<a> links to {a['href']}" for t, a in page.tags if t == "a" and a.get("href") == "#status"]
    if re.search(r"\.status\b", css_text()):
        fails.append("style.css still styles .status")
    return fails


def check_no_prerelease(page):
    """A release is out: no page text, meta tag or og.png label calls melani a pre-release, except the
    one sentence naming PRERELEASE as the GitHub pre-release it is."""
    named = re.compile(re.escape(PRERELEASE) + r"[^.<]*\bpre-release\b")
    files = [ROOT / "index.html", ROOT / "tools" / "build_assets.py"]
    return [f"{f.relative_to(ROOT)} says pre-release" for f in files
            if f.exists() and re.search(r"pre[- ]?release", named.sub("", f.read_text(encoding="utf-8")), re.IGNORECASE)]


def check_install_routes(page):
    """Install is split by where you flash: the browser route (install or update) and the computer route,
    whose update and clean install are subheads under it rather than routes of their own."""
    html = (ROOT / "index.html").read_text(encoding="utf-8") if (ROOT / "index.html").exists() else ""
    m = re.search(r'<section id="install".*?</section>', html, re.S)
    sec = m.group(0) if m else ""
    want_h3 = ["In the browser", "From a computer"]
    want_h4 = ["Update, settings stay", "Clean install, settings erased"]
    fails = []
    if [norm(re.sub(r"<[^>]+>", "", h)) for h in re.findall(r"<h3[^>]*>(.*?)</h3>", sec, re.S)] != want_h3:
        fails.append(f"install <h3>s are not {want_h3}")
    if [norm(re.sub(r"<[^>]+>", "", h)) for h in re.findall(r"<h4[^>]*>(.*?)</h4>", sec, re.S)] != want_h4:
        fails.append(f"install <h4>s are not {want_h4}")
    if "First install or update" not in page.flasher:
        fails.append("browser route does not say it covers updates too")
    if not re.search(r"(?m)^\.route h4\s*\{", css_text()):
        fails.append("style.css has no .route h4 rule")
    return fails


def check_no_local_paths(page):
    """Published text files must not name paths on the author's machine."""
    files = [ROOT / n for n in ("index.html", "style.css", "site.js", "favicon.svg")] + sorted((ROOT / "tools").glob("*.py"))
    return [f"{f.relative_to(ROOT)} names a local path" for f in files
            if f.exists() and re.search("/" + "home/|/" + "Users/", f.read_text(encoding="utf-8"))]  # split so this line does not match itself


def main():
    page = load_page()
    checks = [(n, f) for n, f in globals().items() if n.startswith("check_") and callable(f)]
    failed = 0
    for name, fn in checks:
        fails = fn(page)
        if fails:
            failed += 1
            for msg in fails[:12]:
                print(f"FAIL {name}: {msg}")
            if len(fails) > 12:
                print(f"FAIL {name}: ... {len(fails) - 12} more")
    if failed:
        print(f"FAILED ({failed} of {len(checks)})")
        return 1
    print(f"OK ({len(checks)} checks)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
