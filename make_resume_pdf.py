#!/usr/bin/env python3
"""Turn resume.html into a one-page A4 PDF.

Setup:  pip install playwright pypdf && playwright install chromium
Run:    python make_resume_pdf.py      (from the folder with resume.html)
"""
import re
from io import BytesIO
from pathlib import Path

from playwright.sync_api import sync_playwright
from pypdf import PdfReader

SOURCE = Path("resume.html")
OUTPUT = Path("Raghav_Kumar_Resume.pdf")

MIN_SCALE = 0.7  # below this the text is too small to read comfortably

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

/* Heading sizes come from the site's CSS. Gaps are about half the site's values. */
main h2, main h2.company { color: #000 !important; line-height: 1.25 !important; }
main h2 { margin-block: 1.1rem .25rem !important; }
main h2.company { margin-block: .7rem .25rem !important; }
main h2 + h2.company { margin-block-start: 0 !important; }
main .role { margin-block: 0 !important; }
main ul + .role { margin-block-start: .5rem !important; }
main ul { margin-block: .25rem 0 !important; }
main li { margin: 0 0 .12rem !important; }
.role time { white-space: nowrap; }
#pdf-contact { font-size: .78em; white-space: nowrap; text-align: center; margin: .3em 0 .6em; }
a, a:hover { color: #000 !important; text-decoration: none !important; }
"""


def contacts():
    html = SOURCE.read_text(encoding="utf-8")
    footer = re.search(r"<footer.*?</footer>", html, re.S)
    patterns = {
        "Email": r'href="mailto:([^"?]+)',
        "LinkedIn": r'href="(https?://(?:www\.)?linkedin\.com/[^"]+)',
        "GitHub": r'href="(https?://(?:www\.)?github\.com/[^"]+)',
    }
    found = {}
    for name, pattern in patterns.items():
        match = re.search(pattern, footer.group(0) if footer else "")
        if not match:
            raise SystemExit(f"{name} link not found in the footer of {SOURCE}")
        found[name] = match.group(1)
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
        # Education: "Degree, School    Date" on one line
        page.evaluate("""() => document.querySelectorAll('section').forEach(section => {
            const title = section.querySelector('h2');
            if (!title || title.textContent.trim() !== 'Education') return;
            section.querySelectorAll('h2.company').forEach(school => {
                const role = school.nextElementSibling;
                if (!role || !role.matches('.role')) return;
                role.querySelector('span').append(', ' + school.textContent.trim());
                school.remove();
            });
        })""")
        page.evaluate("document.fonts.ready")

        # Make the column as wide as the longest bullet, then work out the print scale
        scale = page.evaluate("""([width, height]) => {
            const main = document.querySelector('main') || document.body;
            const items = [...document.querySelectorAll('li')];
            const longest = Math.max(...items.map(li => {
                const range = document.createRange();
                range.selectNodeContents(li);
                return range.getBoundingClientRect().right - main.getBoundingClientRect().left;
            }));
            main.style.setProperty('width', Math.ceil(longest) + 1 + 'px', 'important');
            const box = main.getBoundingClientRect();
            main.style.setProperty('margin-left', 'auto', 'important');
            main.style.setProperty('margin-right', 'auto', 'important');
            return Math.min(width / box.width, height / box.height, 2) * 0.99;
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
        while True:
            if scale < MIN_SCALE:
                raise SystemExit("Too much content for one readable page. Trim resume.html.")
            data = page.pdf(format="A4", print_background=True, scale=scale,
                            margin={"top": margin, "bottom": margin, "left": margin, "right": margin})
            if len(PdfReader(BytesIO(data)).pages) == 1:
                break
            scale *= 0.98
        OUTPUT.write_bytes(data)
        browser.close()

    print(f"Saved {OUTPUT} at {scale:.0%} scale")


if __name__ == "__main__":
    main()