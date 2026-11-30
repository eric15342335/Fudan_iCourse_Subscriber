#!/usr/bin/env python3
"""Turn summary Markdown files into PDFs with headless Chrome or Edge.

    python -m scripts.md_to_pdf "temp/summaries/attended-lectures/2026-10-08 操作系统.md"
    python -m scripts.md_to_pdf temp/summaries/attended-lectures --out-dir temp/pdf

A folder converts every ``.md`` in it.  The PDF lands next to the source unless
``--out-dir`` is given.  Needs Chrome or Edge and ``pip install markdown-it-py``
(the CommonMark parser StackEdit uses).  The look comes from stackedit.io/style.css.
That, KaTeX and Prism load from CDNs, so offline you get plain text, raw ``$math$``
and no code colours.
"""

from __future__ import annotations

import argparse
import html
import os
import re
import shutil
import subprocess
import tempfile
import unicodedata
from functools import partial
from pathlib import Path

from markdown_it import MarkdownIt
from markdown_it.rules_core import StateCore
from markdown_it.rules_inline import emphasis
from markdown_it.rules_inline.state_inline import Scanned, StateInline

BROWSERS = (
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
)

STYLE = "https://stackedit.io/style.css"  # the CSS behind StackEdit's own PDF export
KATEX = "https://cdn.jsdelivr.net/npm/katex@0.16.9/dist"
PRISM = "https://cdnjs.cloudflare.com/ajax/libs/prism/1.29.0"

PAGE = """<!doctype html><html lang="zh"><meta charset="utf-8"><title>{title}</title>
<link rel="stylesheet" href="{style}">
<script src="{katex}/katex.min.js"></script>
<script src="{katex}/contrib/auto-render.min.js"></script>
<script src="{prism}/components/prism-core.min.js"></script>
<script src="{prism}/plugins/autoloader/prism-autoloader.min.js"></script>
<style>
@page {{ size: A4; margin: 0.72in 1.224in 0.70in 1.234in; }}
html {{ zoom: 0.7; }}
.stackedit__html > :first-child {{ margin-top: 0; }}
li {{ padding-bottom: 1px; }}
h1:has(+ pre), h2:has(+ pre), h3:has(+ pre), h4:has(+ pre) {{ break-after: avoid; }}
pre, pre code {{ white-space: pre-wrap !important; overflow: visible !important;
  overflow-wrap: anywhere; }}
.stackedit {{ font-family: Lato, "Helvetica Neue", Helvetica, "Microsoft YaHei", "Noto Sans CJK SC", sans-serif; }}
</style>
<body class="stackedit stackedit--pdf"><div class="stackedit__html">{body}</div>
<script>Prism.highlightAll();
renderMathInElement(document.body, {{delimiters: [
  {{left: "$$", right: "$$", display: true}}, {{left: "$", right: "$", display: false}}]}});</script>
"""


def find_browser() -> str:
    """Return the path of an installed Chrome or Edge."""
    for path in BROWSERS:
        if os.path.isfile(path):
            return path
    found = shutil.which("chrome") or shutil.which("msedge")
    if found:
        return found
    raise FileNotFoundError("Chrome or Edge not found")


CJK = re.compile(
    r"[\u1100-\u11ff\u2e80-\u9fff\uac00-\ud7af\uf900-\ufaff\uff00-\uffef\U00020000-\U0003ffff]"
)
CODE = re.compile(r"(```.*?```|`[^`\n]*`)", re.DOTALL)


def cjk_scan_delims(state: StateInline, start: int, can_split_word: bool, /) -> Scanned:
    """Let ``**`` runs open or close next to CJK text such as ``）``, ``。`` or ``后``.

    CommonMark needs a space beside punctuation there, so ``**（x）**后`` stays literal.  A run
    never closes after an opening bracket or opens before a closing one, so nesting is kept.
    """
    found = StateInline.scanDelims(state, start, can_split_word)
    end = start + found.length
    before = state.src[start - 1] if start > 0 else " "
    after = state.src[end] if end < state.posMax else " "
    if (
        state.src[start] != "*"
        or found.length < 2
        or not (CJK.match(before) or CJK.match(after))
    ):
        return found
    return found._replace(
        can_open=found.can_open
        or not (after.isspace() or unicodedata.category(after) in {"Pe", "Pf"}),
        can_close=found.can_close
        or not (before.isspace() or unicodedata.category(before) in {"Ps", "Pi"}),
    )


def cjk_emphasis(state: StateInline, silent: bool) -> bool:
    """Run the stock ``emphasis`` rule with :func:`cjk_scan_delims` on this parse only."""
    if state.src[state.pos] == "*":
        state.scanDelims = partial(cjk_scan_delims, state)  # type: ignore[method-assign]
    return emphasis.tokenize(state, silent)


def lone_dollar(state: StateCore) -> None:
    """Render an escaped ``\\$`` in prose as ``<span>$</span>``; KaTeX never pairs it there."""
    for block in state.tokens:
        for token in block.children or []:
            if token.type == "text_special" and token.markup == "\\$":
                token.type, token.content = "html_inline", "<span>$</span>"


MD = MarkdownIt("commonmark").enable(["table", "strikethrough"])
MD.inline.ruler.at("emphasis", cjk_emphasis)
MD.core.ruler.before("text_join", "lone_dollar", lone_dollar)


MATH = re.compile(r"(?<!\\)\$\$.+?\$\$|(?<!\\)\$(?=\S)[^$\n]*?(?<=\S)\$", re.DOTALL)


def protect_math(text: str) -> tuple[str, list[str]]:
    """Swap formulas for plain tokens so Markdown cannot touch ``_``, ``\\`` or ``*`` in them."""
    found: list[str] = []

    def stash(m: re.Match[str]) -> str:
        found.append(m.group(0))
        return f"$MATHTOKEN{len(found) - 1}END$"

    parts = CODE.split(text)
    return "".join(
        p if i % 2 else MATH.sub(stash, p) for i, p in enumerate(parts)
    ), found


def to_html(markdown: str) -> str:
    """Render summary Markdown to the HTML body, formulas left for KaTeX."""
    text, formulas = protect_math(markdown)
    body = MD.render(text).replace("<pre>", '<pre class="prism">')
    for i, f in enumerate(formulas):
        body = body.replace(f"$MATHTOKEN{i}END$", html.escape(f, quote=False))
    return body


def convert(md_path: Path, pdf_path: Path, browser: str) -> None:
    """Render one Markdown file to a PDF."""
    body = to_html(md_path.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "page.html"
        page.write_text(
            PAGE.format(
                title=md_path.stem, body=body, katex=KATEX, prism=PRISM, style=STYLE
            ),
            encoding="utf-8",
        )
        pdf_path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                browser,
                "--headless",
                "--disable-gpu",
                "--no-pdf-header-footer",
                "--virtual-time-budget=10000",
                f"--user-data-dir={tmp}",
                f"--print-to-pdf={pdf_path.resolve()}",
                page.as_uri(),
            ],
            check=True,
            capture_output=True,
            timeout=120,
        )


def main() -> None:
    """Command-line entry point."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("paths", nargs="+", help="Markdown files or folders")
    ap.add_argument("--out-dir", help="write PDFs here instead of next to the source")
    args = ap.parse_args()

    browser = find_browser()
    sources = [
        f
        for p in map(Path, args.paths)
        for f in (sorted(p.glob("*.md")) if p.is_dir() else [p])
    ]
    for src in sources:
        out = (
            Path(args.out_dir) / (src.stem + ".pdf")
            if args.out_dir
            else src.with_suffix(".pdf")
        )
        convert(src, out, browser)
        print(out)


if __name__ == "__main__":
    main()
