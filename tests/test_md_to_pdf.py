"""Tests for CJK-friendly bold in scripts.md_to_pdf."""

import pytest

pytest.importorskip("markdown_it")  # optional PDF dependency, see requirements-pdf.txt

# pylint: disable=wrong-import-position
from markdown_it import MarkdownIt

from scripts import md_to_pdf


def stock(text: str) -> str:
    md = MarkdownIt("commonmark").enable(["table", "strikethrough"])
    return md.render(text).replace("<pre>", '<pre class="prism">')


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("**Lab3（领域模型）**最迟", "<strong>Lab3（领域模型）</strong>最迟"),
        ("**关系之中。**教材", "<strong>关系之中。</strong>教材"),
        ("前**（x）**", "前<strong>（x）</strong>"),
        ("**“集合”**是", "<strong>“集合”</strong>是"),
        (r"写成 **2..\***，因为后文", "写成 <strong>2..*</strong>，因为后文"),
        (r"**2..\***后", "<strong>2..*</strong>后"),
        (r"**a\\**后", "<strong>a\\</strong>后"),
        ("**x!**𠀀", "<strong>x!</strong>𠀀"),
        ("**甲（**乙**）丙**", "<strong>甲（<strong>乙</strong>）丙</strong>"),
        ("**结论（$a**b**c$）**成立", "<strong>结论（$a**b**c$）</strong>成立"),
        ("**note:**$x$", "<strong>note:</strong>$x$"),
        ("$x$**(note)**", "$x$<strong>(note)</strong>"),
        (r"输入 \$75、输出 \$150", "输入 <span>$</span>75、输出 <span>$</span>150"),
        (
            r"\$75，见 **注** 与 \$150",
            "<span>$</span>75，见 <strong>注</strong> 与 <span>$</span>150",
        ),
        ("[资料](p/$x$)", '<a href="p/$x$">资料</a>'),
        (r"[资料](course/\$1)", '<a href="course/$1">资料</a>'),
        (r"``echo \$HOME``", r"<code>echo \$HOME</code>"),
        ("用指针 p*，再用 q*。", "用指针 p*，再用 q*。"),
        ("`**（x）**后`", "<code>**（x）**后</code>"),
        ("前_（x）_后", "前_（x）_后"),
    ],
)
def test_to_html(source: str, expected: str) -> None:
    assert md_to_pdf.to_html(source) == f"<p>{expected}</p>\n"


@pytest.mark.parametrize(
    "source",
    [
        r"**a\*b **next**",
        r"\**a\*b**",
        r"``**a\*b**``",
        "    **a\\*b**",
        r"[x](**a\*b**)",
        "**“hello”**world",
        "**bold** and *em* and ~~gone~~",
    ],
)
def test_matches_commonmark_without_cjk(source: str) -> None:
    assert md_to_pdf.to_html(source) == stock(source)


def test_other_parsers_untouched() -> None:
    assert md_to_pdf.to_html("**（x）**后") == "<p><strong>（x）</strong>后</p>\n"
    assert stock("**（x）**后") == "<p>**（x）**后</p>\n"
