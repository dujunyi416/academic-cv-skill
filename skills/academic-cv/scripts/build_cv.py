"""把 cv.json 排成中英文两版学术 CV：Word、PDF，外加一个并排预览的网页。

  python build_cv.py cv.json 输出文件夹

[[……]] 会标黄（还缺的信息），**……** 会加粗（作者名单里自己的名字）。
"""

from __future__ import annotations

import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

COLORS = {"navy": "1F3A5F", "green": "23493C", "wine": "6B2334"}
FILES = {"zh": "CV_中文", "en": "CV_English"}
MARK = re.compile(r"(\[\[.+?\]\]|\*\*.+?\*\*)")

for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8", errors="replace")


def say(value, lang: str) -> str:
    """取这一版的文字；只写了一个字符串就两版共用（邮箱、网址）。"""
    if isinstance(value, dict):
        return str(value.get(lang) or "").strip()
    return str(value or "").strip()


def parts(text: str):
    """拆成 (文字, 是否标黄, 是否加粗)。"""
    for bit in MARK.split(text):
        if bit.startswith("[[") and bit.endswith("]]"):
            yield bit[2:-2], True, False
        elif bit.startswith("**") and bit.endswith("**") and len(bit) > 4:
            yield bit[2:-2], False, True
        elif bit:
            yield bit, False, False


# ---- 检查 ----

def check(cv: dict) -> list[str]:
    """漏翻的地方。"""
    missing = []

    def walk(node, where: str) -> None:
        if isinstance(node, dict) and ({"zh", "en"} & node.keys()):
            for lang in ("zh", "en"):
                if not say(node, lang):
                    missing.append(f"{where} 缺{'中文' if lang == 'zh' else '英文'}")
        elif isinstance(node, dict):
            for key, value in node.items():
                walk(value, f"{where}.{key}" if where else key)
        elif isinstance(node, list):
            for i, value in enumerate(node, 1):
                walk(value, f"{where}[{i}]")

    walk(cv, "")
    return missing


def gaps(cv: dict, lang: str) -> list[str]:
    found = []

    def walk(node) -> None:
        if isinstance(node, dict) and ({"zh", "en"} & node.keys()):
            found.extend(re.findall(r"\[\[(.+?)\]\]", say(node, lang)))
        elif isinstance(node, dict):
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(cv)
    return found


# ---- 网页（也用来出 PDF） ----

CSS = """
@page { size: A4; margin: 18mm 19mm; }
* { box-sizing: border-box; }
body { margin: 0; color: #1c1c1c; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
.cv { font: 10.5pt/1.5 Cambria, Georgia, "Times New Roman", serif; }
.cv[lang=zh] { font-family: Cambria, "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", sans-serif; font-size: 10pt; line-height: 1.62; }
h1 { font: 400 27pt/1.15 Georgia, Cambria, serif; letter-spacing: .01em; color: var(--ink); margin: 0; }
.cv[lang=zh] h1 { font-family: Georgia, "Source Han Serif SC", "Noto Serif SC", "Songti SC", "SimSun", serif; letter-spacing: .14em; }
.tag { margin: 5pt 0 0; color: #4a4a4a; }
.contact { margin: 2pt 0 0; color: #6a6a6a; font-size: .93em; }
h2 { font-size: 10.5pt; font-weight: 700; letter-spacing: .09em; text-transform: uppercase; color: var(--ink); margin: 17pt 0 7pt; padding-bottom: 3pt; border-bottom: .75pt solid var(--ink); break-after: avoid; }
.cv[lang=zh] h2 { font-size: 11pt; letter-spacing: .16em; }
p { margin: 0; }
.item { margin-bottom: 8pt; break-inside: avoid; }
.top { display: flex; justify-content: space-between; gap: 16pt; align-items: baseline; }
.head { font-weight: 700; }
.date { color: #5a5a5a; white-space: nowrap; font-size: .95em; }
.sub { color: #4a4a4a; font-style: italic; }
.cv[lang=zh] .sub { font-style: normal; }
ul { margin: 3pt 0 0; padding-left: 13pt; }
li { margin: 1.5pt 0; padding-left: 2pt; }
li::marker { color: var(--ink); font-size: .8em; }
.row { display: grid; grid-template-columns: 82pt 1fr; gap: 10pt; margin: 2pt 0; }
.row b { font-weight: 700; }
mark { background: #ffec99; color: inherit; padding: 0 2pt; border-radius: 2pt; }
"""

PREVIEW = """
@media screen {
  body { background: #e9e8e4; }
  main { display: flex; flex-wrap: wrap; justify-content: center; gap: 28px; padding: 32px 24px 56px; }
  .sheet { width: 210mm; min-height: 297mm; background: #fff; padding: 18mm 19mm; box-shadow: 0 1px 3px rgba(0,0,0,.12), 0 14px 40px rgba(0,0,0,.10); }
}
@media print { .sheet + .sheet { break-before: page; } }
"""


def rich(text: str) -> str:
    out = []
    for bit, gap, bold in parts(text):
        bit = html.escape(bit)
        out.append(f"<mark>{bit}</mark>" if gap else f"<b>{bit}</b>" if bold else bit)
    return "".join(out)


def cv_html(cv: dict, lang: str) -> str:
    out = [f'<article class="cv" lang="{lang}">', f"<h1>{rich(say(cv['name'], lang))}</h1>"]
    if say(cv.get("tagline"), lang):
        out.append(f'<p class="tag">{rich(say(cv["tagline"], lang))}</p>')
    contact = [rich(say(c, lang)) for c in cv.get("contact", []) if say(c, lang)]
    if contact:
        out.append(f'<p class="contact">{" &nbsp;·&nbsp; ".join(contact)}</p>')
    for section in cv.get("sections", []):
        out.append(f"<section><h2>{rich(say(section['title'], lang))}</h2>")
        if say(section.get("text"), lang):
            out.append(f"<p>{rich(say(section['text'], lang))}</p>")
        for item in section.get("items", []):
            head = say(item.get("head"), lang)
            kind = "cite" if "**" in head else "head"  # 论文条目：只加粗自己的名字
            out.append(f'<div class="item"><div class="top"><span class="{kind}">{rich(head)}</span>'
                       f'<span class="date">{rich(say(item.get("date"), lang))}</span></div>')
            if say(item.get("sub"), lang):
                out.append(f'<p class="sub">{rich(say(item["sub"], lang))}</p>')
            points = [say(p, lang) for p in item.get("points", []) if say(p, lang)]
            if points:
                out.append("<ul>" + "".join(f"<li>{rich(p)}</li>" for p in points) + "</ul>")
            out.append("</div>")
        for row in section.get("rows", []):
            out.append(f'<div class="row"><b>{rich(say(row["label"], lang))}</b><span>{rich(say(row["value"], lang))}</span></div>')
        out.append("</section>")
    return "".join(out) + "</article>"


def page(body: str, ink: str, title: str, extra: str = "", lang: str = "zh") -> str:
    return (f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f"<title>{html.escape(title)}</title><style>:root{{--ink:#{ink}}}{CSS}{extra}</style></head><body>{body}</body></html>")


def browsers() -> list[str]:
    """先找 Chrome，再找 Edge（Windows 自带）；Mac、Linux 同样。"""
    spots = [Path(os.environ[base]) / tail
             for tail in ("Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe")
             for base in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA") if os.environ.get(base)]
    spots += [Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
              Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge")]
    named = [shutil.which(n) for n in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge")]
    return [str(p) for p in spots if p.is_file()] + [n for n in named if n]


def to_pdf(source: str, target: Path, exe: str, wait: float = 20) -> bool:
    """让浏览器在后台打印；PDF 一写完就收工，不等浏览器自己退出（有时它不退）。"""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        src, out = Path(tmp).resolve() / "cv.html", Path(tmp).resolve() / "cv.pdf"
        src.write_text(source, encoding="utf-8")
        try:
            proc = subprocess.Popen(
                [exe, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={src.parent / 'profile'}",
                 "--no-pdf-header-footer", f"--print-to-pdf={out}", src.as_uri()],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            return False
        end = time.monotonic() + wait
        while time.monotonic() < end:
            if out.is_file() and out.read_bytes().rstrip().endswith(b"%%EOF"):
                break
            if proc.poll() not in (None, 0):
                break
            time.sleep(0.2)
        try:
            proc.wait(3)
        except subprocess.TimeoutExpired:
            proc.kill()
        if not (out.is_file() and out.stat().st_size):
            return False
        shutil.copyfile(out, target)
        return True


# ---- Word ----

def to_docx(cv: dict, lang: str, ink: str, target: Path) -> None:
    from docx import Document
    from docx.enum.text import WD_TAB_ALIGNMENT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Mm, Pt, RGBColor

    zh, color, grey = lang == "zh", RGBColor.from_string(ink), RGBColor(0x5A, 0x5A, 0x5A)
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Mm(210), Mm(297)
    sec.left_margin = sec.right_margin = Mm(19)
    sec.top_margin = sec.bottom_margin = Mm(18)
    width = sec.page_width - sec.left_margin - sec.right_margin

    def font(style_or_run, latin: str, east: str) -> None:
        style_or_run.font.name = latin
        fonts = style_or_run._element.get_or_add_rPr().get_or_add_rFonts()
        fonts.set(qn("w:eastAsia"), east)

    base = doc.styles["Normal"]
    base.font.size = Pt(10 if zh else 10.5)
    font(base, "Cambria", "Microsoft YaHei")
    base.paragraph_format.space_after = base.paragraph_format.space_before = Pt(0)
    base.paragraph_format.line_spacing = 1.0 if zh else 1.18  # 微软雅黑自带的行距就宽

    def write(par, text: str, size=None, tint=None, bold=False, italic=False) -> None:
        for bit, gap, strong in parts(text):
            run = par.add_run(bit)
            run.bold, run.italic = bold or strong, italic
            if size:
                run.font.size = Pt(size)
            if tint is not None:
                run.font.color.rgb = tint
            if gap:
                shade = OxmlElement("w:shd")  # 比 Word 自带的荧光黄柔和
                for key, val in (("val", "clear"), ("color", "auto"), ("fill", "FFEC99")):
                    shade.set(qn(f"w:{key}"), val)
                run._element.get_or_add_rPr().append(shade)

    def para(before=0, after=0, keep=False):
        par = doc.add_paragraph()
        par.paragraph_format.space_before, par.paragraph_format.space_after = Pt(before), Pt(after)
        par.paragraph_format.keep_with_next = keep
        return par

    name = para()
    write(name, say(cv["name"], lang), size=25, tint=color)
    for run in name.runs:
        font(run, "Georgia", "SimSun")
    if say(cv.get("tagline"), lang):
        write(para(before=3), say(cv["tagline"], lang), tint=RGBColor(0x4A, 0x4A, 0x4A))
    contact = [say(c, lang) for c in cv.get("contact", []) if say(c, lang)]
    if contact:
        write(para(before=1), "  ·  ".join(contact), size=9.5, tint=grey)

    for section in cv.get("sections", []):
        title = para(before=14, after=5, keep=True)
        text = say(section["title"], lang)
        write(title, text if zh else text.upper(), size=11 if zh else 10.5, tint=color, bold=True)
        for run in title.runs:  # 字距拉开一点
            gap = OxmlElement("w:spacing")
            gap.set(qn("w:val"), "30" if zh else "16")
            run._element.get_or_add_rPr().append(gap)
        border, line = OxmlElement("w:pBdr"), OxmlElement("w:bottom")
        for key, val in (("val", "single"), ("sz", "6"), ("space", "3"), ("color", ink)):
            line.set(qn(f"w:{key}"), val)
        border.append(line)
        ppr = title._p.get_or_add_pPr()
        ppr.insert_element_before(border, "w:shd", "w:tabs", "w:suppressAutoHyphens", "w:spacing", "w:ind", "w:jc", "w:rPr")

        if say(section.get("text"), lang):
            write(para(), say(section["text"], lang))
        for item in section.get("items", []):
            points = [say(p, lang) for p in item.get("points", []) if say(p, lang)]
            sub = say(item.get("sub"), lang)
            top = para(before=3, keep=bool(points or sub))
            top.paragraph_format.tab_stops.add_tab_stop(width, WD_TAB_ALIGNMENT.RIGHT)
            head = say(item.get("head"), lang)
            write(top, head, bold="**" not in head)
            if say(item.get("date"), lang):
                top.add_run("\t")
                write(top, say(item["date"], lang), size=9.5, tint=grey)
            if sub:
                write(para(keep=bool(points)), sub, tint=RGBColor(0x4A, 0x4A, 0x4A), italic=not zh)
            for i, point in enumerate(points):
                li = doc.add_paragraph(style="List Bullet")
                li.paragraph_format.left_indent, li.paragraph_format.first_line_indent = Mm(5), Mm(-4)
                li.paragraph_format.space_before = Pt(1.5)
                li.paragraph_format.space_after = Pt(4 if i == len(points) - 1 else 0)
                write(li, point)
        for row in section.get("rows", []):
            par = para(before=1.5)
            par.paragraph_format.tab_stops.add_tab_stop(Mm(32))
            par.paragraph_format.left_indent, par.paragraph_format.first_line_indent = Mm(32), Mm(-32)
            write(par, say(row["label"], lang), bold=True)
            par.add_run("\t")
            write(par, say(row["value"], lang))
    doc.core_properties.author = re.sub(r"\[\[|\]\]", "", say(cv["name"], lang))
    doc.core_properties.title = "Curriculum Vitae" if not zh else "学术简历"
    doc.save(target)


def pages(pdf: Path) -> int:
    return len(re.findall(rb"/Type\s*/Page\b(?!s)", pdf.read_bytes()))


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    cv, out = json.loads(Path(argv[0]).read_text(encoding="utf-8")), Path(argv[1])
    out.mkdir(parents=True, exist_ok=True)
    ink = COLORS.get(cv.get("color", "navy"), COLORS["navy"])
    made = []
    for lang, stem in FILES.items():
        try:
            to_docx(cv, lang, ink, out / f"{stem}.docx")
            made.append(f"{stem}.docx")
        except ImportError:
            print("没出 Word：先运行 pip install python-docx，再来一次。")
        source = page(cv_html(cv, lang), ink, stem, lang=lang)
        if any(to_pdf(source, out / f"{stem}.pdf", exe) for exe in browsers()):
            n = pages(out / f"{stem}.pdf")
            made.append(f"{stem}.pdf（{n} 页）" if n else f"{stem}.pdf")
    sheets = "".join(f'<div class="sheet">{cv_html(cv, lang)}</div>' for lang in FILES)
    (out / "CV_预览.html").write_text(page(f"<main>{sheets}</main>", ink, "学术 CV 预览", PREVIEW), encoding="utf-8")
    made.append("CV_预览.html")
    print("做好了：" + "、".join(made))
    if not any(".pdf" in m for m in made):
        print("没出 PDF：打开 CV_预览.html，按 Ctrl+P 另存为 PDF。")
    todo = gaps(cv, "zh")
    print(f"标黄待补 {len(todo)} 处" + ("：" + "、".join(re.sub(r"^待补[：:]\s*", "", t) for t in todo) if todo else ""))
    missing = check(cv)
    if missing:
        print("漏翻：" + "、".join(missing))
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
