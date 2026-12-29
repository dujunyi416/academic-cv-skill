"""检查 cv.json，排成中英文两版学术 CV：Word、PDF，外加并排预览的网页。

  python build_cv.py cv.json 输出文件夹
  python build_cv.py cv.json --check                                      只检查，不出文件
  python build_cv.py cv-学校.json 输出文件夹 --school school.json --base cv.json
                                                                          按梦校要求排版，出核对表，和底稿比对

文字里 [[……]] 是待补（会标黄），**……** 是加粗（引用里自己的名字）。
有「要改」的问题时退出码是 1，文件照样生成，方便对着看。
"""

from __future__ import annotations

import argparse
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

import school as target

LANGS = ("zh", "en")
MARK = re.compile(r"(\[\[.+?\]\]|\*\*.+?\*\*)")

# 每段正文的参考范围：(中文字数, 英文词数)；和 references/sections.md 的表一致
PER_ITEM = {"education": ((20, 160), (10, 110)), "research": ((60, 200), (40, 130)),
            "projects": ((25, 100), (15, 65)), "work": ((30, 130), (20, 85))}
PER_SECTION = {"interests": ((20, 90), (10, 60)), "skills": ((20, 160), (10, 100))}
POINTS = {"education": (1, 4), "research": (3, 4), "projects": (1, 2), "work": (1, 3)}
LONGEST = {"zh": 60, "en": 35}
NEED_DATE = {"education", "research", "projects", "work"}
WEAK = {
    "zh": re.compile(r"本人|我(?!国|校|院)|性格开朗|吃苦耐劳|积极主动|认真负责|团队协作精神|学习能力强|精通|显著成果"),
    "en": re.compile(r"\b(?:I|my|me|responsible for|hard-?working|passionate|team player|detail-oriented|various|a lot of)\b"),
}

for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8", errors="replace")


def say(value, lang: str) -> str:
    """取这一版的文字；只写了一个字符串就两版共用（邮箱、网址）。"""
    if isinstance(value, dict):
        return str(value.get(lang) or "").strip()
    return str(value or "").strip()


def plain(text: str) -> str:
    """去掉待补和加粗的记号。"""
    return text.replace("[[", "").replace("]]", "").replace("**", "")


def is_text(node) -> bool:
    return isinstance(node, dict) and bool({"zh", "en"} & node.keys())


def texts(node):
    """所有双语文字，按出现的顺序。"""
    if is_text(node):
        yield node
    elif isinstance(node, dict):
        for value in node.values():
            yield from texts(value)
    elif isinstance(node, list):
        for value in node:
            yield from texts(value)


def parts(text: str):
    """拆成 (文字, 是否待补, 是否加粗)。"""
    for bit in MARK.split(text):
        if bit.startswith("[[") and bit.endswith("]]"):
            yield bit[2:-2], True, False
        elif bit.startswith("**") and bit.endswith("**") and len(bit) > 4:
            yield bit[2:-2], False, True
        elif bit:
            yield bit, False, False


# ---- 检查 ----

def count(text: str, lang: str) -> int:
    """中文数汉字，一串英文或数字算一个；英文数单词。待补的不算。"""
    text = re.sub(r"\[\[.+?\]\]", " ", text).replace("**", "")
    words = re.findall(r"[A-Za-z0-9][A-Za-z0-9.,/%&'’-]*", text)
    return len(words) + (len(re.findall(r"[\u4e00-\u9fff]", text)) if lang == "zh" else 0)


def body(item: dict, lang: str) -> str:
    return " ".join(say(p, lang) for p in item.get("points", []))


def review(cv: dict) -> tuple[list[tuple[str, str, str, str]], list[str], list[str]]:
    """返回 (字数表, 要改, 提醒)。"""
    table, must, hints = [], [], []

    def measure(name: str, text: dict, limits) -> None:
        cells = []
        for lang, (low, high) in zip(LANGS, limits):
            n = count(text[lang], lang)
            state = "偏少" if n < low else "偏多" if n > high else "合适"
            cells.append(f"{n} {'字' if lang == 'zh' else '词'}（{low}～{high}）{state}")
            if state != "合适":
                hints.append(f"{name}：{'中文' if lang == 'zh' else '英文'}{state}，现在 {n}，参考 {low}～{high}")
        table.append((name, *cells))

    for node in texts(cv):
        for lang in LANGS:
            if not say(node, lang):
                other = say(node, "en" if lang == "zh" else "zh")
                must.append(f"缺{'中文' if lang == 'zh' else '英文'}：{other[:40]}")

    for section in cv.get("sections", []):
        kind, title = section.get("type", ""), say(section.get("title"), "zh")
        if kind == "interests":
            measure(title, {l: say(section.get("text"), l) for l in LANGS}, PER_SECTION[kind])
        if kind == "skills":
            measure(title, {l: " ".join(say(r.get("value"), l) for r in section.get("rows", [])) for l in LANGS}, PER_SECTION[kind])
        for item in section.get("items", []):
            name = f"{title} · {plain(say(item.get('head'), 'zh'))[:16]}"
            if kind in PER_ITEM:
                measure(name, {l: body(item, l) for l in LANGS}, PER_ITEM[kind])
                low, high = POINTS[kind]
                n = len(item.get("points", []))
                if not low <= n <= high:
                    hints.append(f"{name}：现在 {n} 条，参考 {low}～{high} 条")
            if kind in NEED_DATE and not say(item.get("date"), "zh"):
                must.append(f"{name}：没写时间，不知道就写 [[待补：起止时间]]")
            for point in item.get("points", []):
                for lang in LANGS:
                    n = count(say(point, lang), lang)
                    if n > LONGEST[lang]:
                        hints.append(f"{name}：有一条{'中文' if lang == 'zh' else '英文'}太长（{n}），拆开或删短：{say(point, lang)[:24]}…")
        # 中英文里的数字要对得上，日期和引用不比
        for node in [*texts([i.get("points", []) for i in section.get("items", [])]), *texts(section.get("rows", [])), *texts(section.get("text"))]:
            zh, en = (numbers(say(node, l)) for l in LANGS)
            if zh != en and say(node, "zh") and say(node, "en"):
                must.append(f"中英文数字不一致：{say(node, 'zh')[:24]}… 中文 {'、'.join(zh) or '无'}，英文 {'、'.join(en) or '无'}")

    for node in texts(cv.get("sections", [])):
        for lang in LANGS:
            for hit in dict.fromkeys(WEAK[lang].findall(say(node, lang))):
                must.append(f"换掉「{hit}」：{say(node, lang)[:36]}")
    return table, must, hints


def numbers(text: str) -> list[str]:
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text)
    return sorted(re.findall(r"\d+(?:\.\d+)?", re.sub(r"\b(\d{4})\.\d{1,2}(?!\d)", r"\1", text)))  # 2026.05 只比年份


def against_base(cv: dict, base: dict) -> list[str]:
    """定制版和底稿比：只许改先后和详略，不许多出数字、经历和论文。"""
    found = []
    for lang in LANGS:
        known = set(numbers(" ".join(say(n, lang) for n in texts(base))))
        for node in texts(cv):
            extra = [n for n in numbers(say(node, lang)) if n not in known]
            if extra:
                found.append(f"底稿里没有的数字 {'、'.join(extra)}：{say(node, lang)[:36]}")
    keep = lambda doc, key: {plain(say(i[key], "zh")) for s in doc.get("sections", []) for i in s.get("items", []) if key in i and s.get("type") != "referees"}
    for key, label in (("head", "经历"), ("cite", "论文或报告")):
        found += [f"底稿里没有的{label}：{x[:36]}" for x in sorted(keep(cv, key) - keep(base, key))]
    return found


def gaps(cv: dict) -> list[str]:
    found = [g for node in texts(cv) for g in re.findall(r"\[\[(.+?)\]\]", say(node, "zh"))]
    return [re.sub(r"^待补[：:]\s*", "", g) for g in found]


# ---- 网页（也用来出 PDF） ----

CSS = """
@page { size: A4; margin: 20mm; @top-right { content: "__RUN__" counter(page) "__END__"; font: 9pt "Times New Roman", SimSun, "Songti SC", serif; color: #000; } }
@page :first { @top-right { content: none; } }
* { box-sizing: border-box; }
body { margin: 0; color: #000; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
p { margin: 0; }
.cv { font: 10.5pt/1.32 "Times New Roman", Times, serif; }
.cv[lang=zh] { font-family: "Times New Roman", SimSun, "Songti SC", "Noto Serif CJK SC", serif; line-height: 1.5; }
.cv b, .cv h1, .cv h2, .cv .head { font-weight: 700; }
.cv[lang=zh] :is(b, h1, h2, .head) { font-family: "Times New Roman", SimHei, "Heiti SC", "Noto Sans CJK SC", sans-serif; }
.cv[lang=zh] :is(h1, h2, .head, .row b) { font-weight: 400; }
h1 { font-size: 17pt; line-height: 1.2; text-align: center; letter-spacing: .04em; margin: 0; }
.cv[lang=zh] h1 { letter-spacing: .25em; text-indent: .25em; }
.contact { text-align: center; margin-top: 4pt; font-size: 10pt; }
h2 { font-size: 10.5pt; line-height: 1.3; letter-spacing: .05em; text-transform: uppercase; margin: 12pt 0 5pt; padding-bottom: 1.5pt; border-bottom: .75pt solid #000; break-after: avoid; }
.cv[lang=zh] h2 { font-size: 11pt; letter-spacing: .1em; }
.item { margin-bottom: 6pt; }
.line { display: flex; justify-content: space-between; gap: 14pt; align-items: baseline; break-after: avoid; }
.line > :last-child { white-space: nowrap; text-align: right; }
.role { font-style: italic; }
.cv[lang=zh] .role { font-style: normal; }
ul { margin: 1.5pt 0 0; padding-left: 14pt; }
li { margin: 0 0 1pt; padding-left: 1pt; break-inside: avoid; }
.cite { padding-left: 18pt; text-indent: -18pt; margin-bottom: 4pt; break-inside: avoid; }
.row { display: grid; grid-template-columns: 78pt 1fr; gap: 8pt; margin-bottom: 1.5pt; }
mark { background: #ffec99; color: inherit; padding: 0 1.5pt; }
"""


def style_css(style: dict) -> str:
    """在默认样式上盖一层：纸张、字体、字号、边距、行距；tight 是收紧一档。"""
    (width, height), size, margin = target.PAPERS[style["paper"]], style["size"], style["margin"]
    font = re.sub(r"[^\w -]", "", style["font"])
    tight = style["tight"]
    line_en, line_zh = (style["line"],) * 2 if style["line"] else (1.22, 1.4) if tight else (1.32, 1.5)
    css = f"""
@page {{ size: {width}mm {height}mm; margin: {margin:.2f}mm; }}
.cv {{ font-family: "{font}", "Times New Roman", serif; font-size: {size:g}pt; line-height: {line_en}; }}
.cv[lang=zh] {{ line-height: {line_zh}; }}
h2 {{ font-size: {size:g}pt; }} .cv[lang=zh] h2 {{ font-size: {size + .5:g}pt; }}
@media screen {{ .sheet {{ width: {width}mm !important; min-height: {height}mm !important; padding: {margin:.2f}mm !important; }} }}
"""
    return css + ("h2 { margin: 8.5pt 0 3.5pt; } .item { margin-bottom: 4pt; } .cite { margin-bottom: 2.5pt; }" if tight else "")


PREVIEW = """
@media screen {
  body { background: #e6e6e6; }
  main { display: flex; flex-wrap: wrap; justify-content: center; gap: 28px; padding: 32px 24px 56px; }
  .sheet { width: 210mm; min-height: 297mm; background: #fff; padding: 20mm; box-shadow: 0 1px 3px rgba(0,0,0,.14), 0 12px 36px rgba(0,0,0,.10); }
}
@media print { .sheet + .sheet { break-before: page; } }
"""


def rich(text: str) -> str:
    out = []
    for bit, gap, bold in parts(text):
        bit = html.escape(bit)
        out.append(f"<mark>{bit}</mark>" if gap else f"<b>{bit}</b>" if bold else bit)
    return "".join(out)


def two_lines(item: dict, lang: str) -> tuple[tuple[str, str], tuple[str, str]]:
    """有地点：第一行右边写地点，第二行右边写时间。没有地点或第二行：时间提到第一行。"""
    head, place, role, date = (say(item.get(k), lang) for k in ("head", "place", "role", "date"))
    return ((head, place), (role, date)) if place and role else ((head, date), (role, place))


def cv_html(cv: dict, lang: str) -> str:
    out = [f'<article class="cv" lang="{lang}">', f"<h1>{rich(say(cv['name'], lang))}</h1>"]
    contact = [rich(say(c, lang)) for c in cv.get("contact", []) if say(c, lang)]
    if contact:
        out.append(f'<p class="contact">{" &nbsp;|&nbsp; ".join(contact)}</p>')
    for section in cv.get("sections", []):
        out.append(f"<section><h2>{rich(say(section['title'], lang))}</h2>")
        if say(section.get("text"), lang):
            out.append(f"<p>{rich(say(section['text'], lang))}</p>")
        for item in section.get("items", []):
            if say(item.get("cite"), lang):
                out.append(f'<p class="cite">{rich(say(item["cite"], lang))}</p>')
                continue
            (head, right), (role, right2) = two_lines(item, lang)
            out.append(f'<div class="item"><div class="line"><span class="head">{rich(head)}</span><span>{rich(right)}</span></div>')
            if role or right2:
                out.append(f'<div class="line"><span class="role">{rich(role)}</span><span>{rich(right2)}</span></div>')
            points = [say(p, lang) for p in item.get("points", []) if say(p, lang)]
            if points:
                out.append("<ul>" + "".join(f"<li>{rich(p)}</li>" for p in points) + "</ul>")
            out.append("</div>")
        for row in section.get("rows", []):
            out.append(f'<div class="row"><b>{rich(say(row["label"], lang))}</b><span>{rich(say(row["value"], lang))}</span></div>')
        out.append("</section>")
    return "".join(out) + "</article>"


def running(cv: dict, lang: str) -> str:
    return plain(say(cv["name"], lang)) + ("　学术 CV　第 " if lang == "zh" else ", CV – Page ")


def page(content: str, title: str, run: str = "", extra: str = "", lang: str = "zh") -> str:
    css = CSS.replace("__RUN__", re.sub(r'[\\"<>\n]', "", run)).replace("__END__", " 页" if lang == "zh" else "")
    return (f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f"<title>{html.escape(title)}</title><style>{css}{extra}</style></head><body>{content}</body></html>")


def browsers() -> list[str]:
    """先找 Chrome，再找 Edge（Windows 自带）；Mac、Linux 同样。"""
    spots = [Path(os.environ[base]) / tail
             for tail in ("Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe")
             for base in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA") if os.environ.get(base)]
    spots += [Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
              Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge")]
    named = [shutil.which(n) for n in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge")]
    return [str(p) for p in spots if p.is_file()] + [n for n in named if n]


def to_pdf(source: str, path: Path, exe: str, wait: float = 20) -> bool:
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
        shutil.copyfile(out, path)
        return True


def pages(pdf: Path) -> int:
    return len(re.findall(rb"/Type\s*/Page\b(?!s)", pdf.read_bytes()))


# ---- Word ----

def to_docx(cv: dict, lang: str, path: Path, style: dict) -> None:
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Mm, Pt

    zh, tight = lang == "zh", style["tight"]
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = (Mm(x) for x in target.PAPERS[style["paper"]])
    sec.left_margin = sec.right_margin = sec.top_margin = sec.bottom_margin = Mm(style["margin"])
    sec.header_distance = Mm(11)
    width = sec.page_width - sec.left_margin - sec.right_margin

    base = doc.styles["Normal"]
    base.font.name, base.font.size = style["font"], Pt(style["size"])
    base._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), "SimSun")
    base.paragraph_format.space_before = base.paragraph_format.space_after = Pt(0)
    if zh:  # 中文字体在各软件里行高不一样，用固定值
        base.paragraph_format.line_spacing = Pt(style["size"] * (style["line"] * 1.17 if style["line"] else 1.4 if tight else 1.48))
    else:
        base.paragraph_format.line_spacing = style["line"] or (1.0 if tight else 1.08)

    def element(tag: str, **values: str):
        node = OxmlElement(tag)
        for key, value in values.items():
            node.set(qn(f"w:{key}"), value)
        return node

    def write(par, text: str, size=None, bold=False, italic=False, spacing=0) -> None:
        for bit, gap, strong in parts(text):
            run = par.add_run(bit)
            strong = strong or bold
            run.bold, run.italic = strong, italic
            if size:
                run.font.size = Pt(size)
            props = run._element.get_or_add_rPr()
            if zh and strong:
                props.get_or_add_rFonts().set(qn("w:eastAsia"), "SimHei")
            if spacing:
                props.append(element("w:spacing", val=str(spacing)))
            if gap:
                props.append(element("w:shd", val="clear", color="auto", fill="FFEC99"))

    def para(before=0, after=0, keep=False):
        par = doc.add_paragraph()
        par.paragraph_format.space_before, par.paragraph_format.space_after = Pt(before), Pt(after)
        par.paragraph_format.keep_with_next = keep
        return par

    def line(left: str, right: str, keep: bool, before=0, bold=False, italic=False) -> None:
        par = para(before=before, keep=keep)
        par.paragraph_format.tab_stops.add_tab_stop(width, WD_TAB_ALIGNMENT.RIGHT)
        write(par, left, bold=bold, italic=italic)
        if right:
            par.add_run("\t")
            write(par, right)

    # 第二页起的页眉：姓名和页码
    sec.different_first_page_header_footer = True
    top = sec.header.paragraphs[0]
    top.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    write(top, running(cv, lang), size=9)
    number = top.add_run()
    number.font.size = Pt(9)
    for node in (element("w:fldChar", fldCharType="begin"), element("w:instrText"), element("w:fldChar", fldCharType="end")):
        if node.tag == qn("w:instrText"):
            node.text = "PAGE"
        number._element.append(node)
    if zh:
        write(top, " 页", size=9)

    name = para()
    name.paragraph_format.line_spacing = 1.0
    name.alignment = WD_ALIGN_PARAGRAPH.CENTER
    write(name, say(cv["name"], lang), size=17, bold=True, spacing=60 if zh else 12)
    contact = [say(c, lang) for c in cv.get("contact", []) if say(c, lang)]
    if contact:
        par = para(before=3)
        par.alignment = WD_ALIGN_PARAGRAPH.CENTER
        write(par, "  |  ".join(contact), size=10)

    for section in cv.get("sections", []):
        title, text = para(before=8 if tight else 11, after=3 if tight else 4, keep=True), say(section["title"], lang)
        write(title, text if zh else text.upper(), size=style["size"] + (.5 if zh else 0), bold=True, spacing=20 if zh else 10)
        border = OxmlElement("w:pBdr")
        border.append(element("w:bottom", val="single", sz="6", space="1", color="000000"))
        title._p.get_or_add_pPr().insert_element_before(
            border, "w:shd", "w:tabs", "w:suppressAutoHyphens", "w:spacing", "w:ind", "w:jc", "w:rPr")

        if say(section.get("text"), lang):
            write(para(), say(section["text"], lang))
        for i, item in enumerate(section.get("items", [])):
            if say(item.get("cite"), lang):
                par = para(after=4)
                par.paragraph_format.left_indent, par.paragraph_format.first_line_indent = Mm(6), Mm(-6)
                write(par, say(item["cite"], lang))
                continue
            points = [say(p, lang) for p in item.get("points", []) if say(p, lang)]
            (head, right), (role, right2) = two_lines(item, lang)
            second = bool(role or right2)
            line(head, right, keep=second or bool(points), before=5 if i else 0, bold=True)
            if second:
                line(role, right2, keep=bool(points), italic=not zh)
            for point in points:
                li = doc.add_paragraph(style="List Bullet")
                li.paragraph_format.left_indent, li.paragraph_format.first_line_indent = Mm(5), Mm(-4)
                li.paragraph_format.space_after = Pt(1)
                write(li, point)
        for row in section.get("rows", []):
            par = para(after=1)
            par.paragraph_format.tab_stops.add_tab_stop(Mm(30))
            par.paragraph_format.left_indent, par.paragraph_format.first_line_indent = Mm(30), Mm(-30)
            write(par, say(row["label"], lang), bold=True)
            par.add_run("\t")
            write(par, say(row["value"], lang))
    doc.core_properties.author = plain(say(cv["name"], lang))
    doc.core_properties.title = "学术 CV" if zh else "Curriculum Vitae"
    doc.save(path)


def stem(cv: dict, lang: str) -> str:
    """文件名带姓名，方便对方归档：林一_学术CV、Yi_Lin_CV。"""
    name = re.sub(r'[\[\]*<>:"/\\|?\x00-\x1f]', "", say(cv["name"], lang)).strip() or "CV"
    return re.sub(r"\s+", "_", name) + ("_学术CV" if lang == "zh" else "_CV")


def report(cv: dict, base: dict | None) -> int:
    table, must, hints = review(cv)
    if base:
        must += against_base(cv, base)
    if table:
        print("字数（括号里是参考范围）")
        for name, zh, en in table:
            print(f"  {name}：{zh}；{en}")
    for title, rows in (("要改", must), ("提醒", hints), ("待补", gaps(cv))):
        print(f"{title} {len(rows)} 处" + ("" if rows else "，没有"))
        for row in rows:
            print(f"  - {row}")
    return len(must)


def build(cv: dict, out: Path, wish: dict | None) -> tuple[list[str], dict]:
    """出 Word、PDF 和预览。返回文件名，以及核对要用的事实（以英文版为准，交给学校的是它）。"""
    made, styles, facts = [], {}, {"pages": 0, "mb": 0.0, "has_pdf": False, "has_docx": False}
    for lang in LANGS:
        name, style = stem(cv, lang), target.layout(wish)
        if lang == "en":
            name = target.file_stem(wish, plain(say(cv["name"], "en"))) or name
            facts["stem"] = name
        pdf, spare = out / f"{name}.pdf", out / f".{name}.pdf"

        def render(path: Path, how: dict) -> bool:
            source = page(cv_html(cv, lang), name, running(cv, lang), style_css(how), lang)
            return any(to_pdf(source, path, exe) for exe in browsers())

        if render(pdf, style):
            n, small = pages(pdf), target.tighter(style)
            if n > 1 and render(spare, small) and pages(spare) < n:  # 收紧能少一页才收紧
                style, n = small, pages(spare)
                shutil.copyfile(spare, pdf)
            spare.unlink(missing_ok=True)
            made.append(f"{name}.pdf（{n} 页）")
            if lang == "en":
                facts.update(pages=n, mb=pdf.stat().st_size / 1e6, has_pdf=True)
        try:
            to_docx(cv, lang, out / f"{name}.docx", style)
            made.append(f"{name}.docx")
            facts["has_docx"] = True
        except ImportError:
            print("没出 Word：先运行 pip install python-docx，再来一次。")
        styles[lang] = style
    sheets = "".join(f'<div class="sheet">{cv_html(cv, lang)}</div>' for lang in LANGS)
    (out / "预览.html").write_text(page(f"<main>{sheets}</main>", "学术 CV 预览", extra=PREVIEW + style_css(styles["en"])), encoding="utf-8")
    facts["style"] = styles["en"]
    return [*made, "预览.html"], facts


def check_school(cv: dict, wish: dict, facts: dict, out: Path) -> int:
    """按学校要求逐条核对，写核对表。返回不符合的条数。"""
    sections = cv.get("sections", [])
    prose = [say(n, "en") for s in sections for i in s.get("items", []) for n in texts(i.get("points", []))]
    prose += [say(n, "en") for s in sections for n in texts([s.get("text"), s.get("rows", [])])]
    facts.update(sections=[s.get("type", "") for s in sections], spelling=target.spelling(wish, prose),
                 referees=sum(len(s.get("items", [])) for s in sections if s.get("type") == "referees"))
    rows = target.compare(wish, facts)
    (out / "学校要求核对表.html").write_text(target.sheet(wish, rows), encoding="utf-8")
    print(f"学校要求：{wish['name']['zh']} {wish['program']['zh']}，查于 {wish.get('checked', '没写日期')}")
    for row in rows:
        print(f"  [{row['state']}] {row['name']}（{row['level']}）：{row['says']} 现在：{row['mine']}")
    return sum(row["state"] == "不符合" for row in rows)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="检查 cv.json，排成中英文两版学术 CV")
    parser.add_argument("cv")
    parser.add_argument("out", nargs="?")
    parser.add_argument("--check", action="store_true", help="只检查，不出文件")
    parser.add_argument("--school", help="梦校要求 school.json")
    parser.add_argument("--base", help="底稿 cv.json，用来确认定制版没有多出内容")
    args = parser.parse_args(argv)
    if not args.check and not args.out:
        parser.error("要写输出文件夹，或者加 --check")
    read = lambda path: json.loads(Path(path).read_text(encoding="utf-8")) if path else None
    cv, wish, base = read(args.cv), read(args.school), read(args.base)
    problems = report(cv, base)
    if args.check:
        return 1 if problems else 0
    out = target.folder(Path(args.out), wish) if wish else Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    made, facts = build(cv, out, wish)
    if wish:
        problems += check_school(cv, wish, facts, out)
        made.append("学校要求核对表.html")
    print(f"做好了，在 {out}：" + "、".join(made))
    if not facts["has_pdf"]:
        print("没出 PDF：打开 预览.html，按 Ctrl+P 另存为 PDF。")
    return 1 if problems else 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except target.SchoolError as error:
        sys.exit(f"school.json 要改：{error}")
