#!/usr/bin/env python3
"""Turn resume.html into a one-page A4 PDF.

Setup:  pip install playwright pypdf && playwright install chromium
Run:    python make_resume_pdf.py      (from the folder with resume.html)
"""
import re
from pathlib import Path

from playwright.sync_api import sync_playwright
from pypdf import PdfReader

SOURCE = Path("resume.html")
OUTPUT = Path("Raghav_Kumar_Resume.pdf")

# Contact links shown on the PDF
EMAIL = "hello.raghavkumarmakkar@gmail.com"     # address only, without "mailto:"
LINKEDIN = "linkedin.com/in/iraghavkumar"  # full https:// URL
GITHUB = "github.com/RaghupatiRaghav"    # full https:// URL

MARGIN_MM = 12
MM = 96 / 25.4  # CSS pixels per mm
WIDTH = int((210 - 2 * MARGIN_MM) * MM)
HEIGHT = int((297 - 2 * MARGIN_MM) * MM)

CSS = """
header, nav, footer, .download, .navbar, .nav, .footer, #navbar, #footer { display: none !important; }
html, body { margin: 0 !important; padding: 0 !important; background: #fff !important;
             min-height: 0 !important; height: auto !important; }
body, body > div, main, .container { max-width: none !important; width: auto !important;
             margin-left: 0 !important; margin-right: 0 !important;
             padding-left: 0 !important; padding-right: 0 !important; }
.title-row { justify-content: center !important; margin-top: 0 !important; }
main { display: flow-root; }
main p { max-width: none !important; }
li { white-space: nowrap; }
main h1 { font-size: 1.7em !important; }
main h2 { font-size: 1.1em !important; margin-block: .7em .2em !important; }
main h2.company { font-size: 1em !important; margin-block: .35em .1em !important; }
main ul, main .role { margin-block: .1em !important; }
main li { margin: 0 !important; }
.role time { white-space: nowrap; }
#pdf-contact { font-size: .78em; white-space: nowrap; text-align: center; margin: .3em 0 .6em; }
#pdf-contact a { color: #0645ad; }
"""


def find_link(pattern):
    for page in [SOURCE, *sorted(SOURCE.parent.glob("*.html"))]:
        match = re.search(pattern, page.read_text(encoding="utf-8", errors="ignore"))
        if match:
            return match.group(1)
    return ""


def contacts():
    found = {
        "Email": EMAIL or find_link(r'mailto:([^"\'?\s<>]+)'),
        "LinkedIn": LINKEDIN or find_link(r'(https?://(?:www\.)?linkedin\.com/in/[^"\'\s<>]+)'),
        "GitHub": GITHUB or find_link(r'(https?://(?:www\.)?github\.com/[^"\'\s<>]+)'),
    }
    missing = [name for name, value in found.items() if not value]
    if missing:
        raise SystemExit(f"Not found: {', '.join(missing)}. Fill them in at the top of the script.")
    return found


def main():
    links = contacts()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT})
        page.emulate_media(media="print")
        page.goto(SOURCE.resolve().as_uri(), wait_until="networkidle")
        page.add_style_tag(content=CSS)

        # Contact line under your name, showing the actual addresses
        page.evaluate("""links => {
            const box = document.createElement('div');
            box.id = 'pdf-contact';
            Object.entries(links).forEach(([name, value], i) => {
                const a = document.createElement('a');
                a.href = name === 'Email' ? 'mailto:' + value : value;
                a.textContent = value.replace(/^https?:\\/\\/(www\\.)?/, '').replace(/\\/$/, '');
                box.append(i ? '  |  ' : '', a);
            });
            const title = document.querySelector('.title-row') || document.querySelector('h1');
            title ? title.after(box) : document.body.prepend(box);
        }""", links)
        page.evaluate("document.fonts.ready")

        # Make the column as wide as the longest bullet, then scale it to the page
        fits = page.evaluate("""([width, height]) => {
            const main = document.querySelector('main') || document.body;
            const items = [...document.querySelectorAll('li')];
            const longest = Math.max(...items.map(li => {
                const range = document.createRange();
                range.selectNodeContents(li);
                return range.getBoundingClientRect().right - main.getBoundingClientRect().left;
            }));
            main.style.setProperty('width', Math.ceil(longest) + 1 + 'px', 'important');
            const box = main.getBoundingClientRect();
            const zoom = Math.min(width / box.width, height / box.height) * 0.99;
            main.style.zoom = zoom;
            main.style.setProperty('margin-left', 'auto', 'important');
            main.style.setProperty('margin-right', 'auto', 'important');
            return zoom > 0.6;
        }""", [WIDTH, HEIGHT])

        # Stretch near-full one-liners to the right margin (short ones stay natural)
        page.evaluate("""() => document.querySelectorAll('li').forEach(li => {
            const range = document.createRange();
            range.selectNodeContents(li);
            if (range.getBoundingClientRect().width > 0.8 * li.getBoundingClientRect().width)
                li.style.textAlignLast = 'justify';
        })""")

        # Print, and scale down slightly until it really is one page
        margin = f"{MARGIN_MM}mm"
        for _ in range(15):
            page.pdf(path=str(OUTPUT), format="A4", print_background=True,
                     margin={"top": margin, "bottom": margin, "left": margin, "right": margin})
            if len(PdfReader(OUTPUT).pages) == 1:
                break
            page.evaluate("""() => {
                const main = document.querySelector('main') || document.body;
                main.style.zoom = (parseFloat(main.style.zoom) || 1) * 0.98;
            }""")
        browser.close()

    pages = len(PdfReader(OUTPUT).pages)
    print(f"Saved {OUTPUT} ({pages} page{'s' if pages != 1 else ''})")
    if not fits or pages != 1:
        print("Warning: could not fit cleanly on one page; trim some content.")


if __name__ == "__main__":
    main()
