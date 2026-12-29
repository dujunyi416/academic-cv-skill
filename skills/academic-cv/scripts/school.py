"""梦校要求：把 school.json 变成版式设置，再逐条核对，写成一张带出处的核对表。

build_cv.py 会用到，不单独运行。school.json 的格式见 references/target-school.md。
"""

from __future__ import annotations

import html
import re
from pathlib import Path
from urllib.parse import urlsplit

INCH = 25.4
PAPERS = {"A4": (210.0, 297.0), "Letter": (215.9, 279.4)}
LEVELS = ("必须", "建议", "没写", "没查到")
NAMES = {
    "cv": "要不要交 CV", "max_pages": "页数上限", "paper": "纸张", "font": "字体", "font_size": "字号", "margin_in": "边距",
    "line_spacing": "行距", "sections": "必须有的栏目", "referees": "推荐人", "format": "文件格式", "file_size_mb": "文件大小",
    "file_name": "文件命名", "template": "官方模板", "other": "其他要求",
}
SECTION_NAMES = {
    "interests": "研究兴趣", "education": "教育背景", "publications": "论文", "research": "研究经历", "projects": "课程项目",
    "work": "工作经历", "talks": "会议报告", "teaching": "教学", "skills": "技能", "awards": "奖项", "referees": "推荐人",
}
# 只收常见又没有歧义的词；论文题目保留原文拼写，不查
SPELLING = [("analyse", "analyze"), ("analysed", "analyzed"), ("organise", "organize"), ("organised", "organized"), ("behaviour", "behavior"),
            ("behavioural", "behavioral"), ("modelled", "modeled"), ("modelling", "modeling"), ("centre", "center"), ("standardised", "standardized"),
            ("summarised", "summarized"), ("labelled", "labeled"), ("neighbourhood", "neighborhood"), ("colour", "color"), ("optimised", "optimized"),
            ("recognised", "recognized"), ("utilised", "utilized"), ("visualised", "visualized"), ("categorised", "categorized"), ("programme", "program")]


class SchoolError(ValueError):
    """school.json 写得不对。"""


def rules(school: dict) -> dict:
    """有明确数值的要求，{rule: value}。"""
    found = {}
    for need in school.get("requirements", []):
        rule, level = need.get("rule"), need.get("level")
        if rule not in NAMES:
            raise SchoolError(f"不认识的 rule：{rule}，可用：{'、'.join(NAMES)}")
        if level not in LEVELS:
            raise SchoolError(f"{NAMES[rule]} 的 level 要写 {'、'.join(LEVELS)} 中的一个")
        if level in LEVELS[:2] and not str(need.get("source", "")).startswith("http"):
            raise SchoolError(f"{NAMES[rule]} 标了「{level}」，但没写官网出处 source")
        if "value" in need and rule != "other":
            found.setdefault(rule, need["value"])
    return found


def span(value) -> tuple[float, float]:
    low, high = (value if isinstance(value, list) else [value, value])
    return float(low), float(high)


def layout(school: dict | None) -> dict:
    """版式设置。学校没写的用默认；默认不在学校给的范围里，就取范围里最近的。"""
    need = rules(school) if school else {}
    north_america = bool(school) and str(school.get("country", "")).upper() in {"US", "USA", "CA", "CANADA"}
    size_low, size_high = span(need.get("font_size", [10, 12]))
    margin_low, margin_high = (x * INCH for x in span(need.get("margin_in", [0.75, 1])))
    paper = need.get("paper", "Letter" if north_america else "A4")
    if paper not in PAPERS:
        raise SchoolError("paper 只能写 A4 或 Letter")
    return {
        "paper": paper, "font": str(need.get("font", "Times New Roman")), "size": min(max(10.5, size_low), size_high),
        "margin": min(max(20.0, margin_low), margin_high), "line": float(need["line_spacing"]) if "line_spacing" in need else None,
        "least_size": size_low, "least_margin": margin_low, "tight": False,
    }


def tighter(style: dict) -> dict:
    """最后一页只剩几行时收紧一档，但不越过学校的下限。"""
    return {**style, "tight": True, "size": min(style["size"], max(10.0, style["least_size"])),
            "margin": min(style["margin"], max(0.75 * INCH, style["least_margin"]))}


def file_stem(school: dict | None, full_name: str) -> str | None:
    """学校规定的英文文件名；没规定返回 None。"""
    pattern = rules(school).get("file_name") if school else None
    if not pattern:
        return None
    words = re.sub(r"[^\w\s'-]", "", full_name).split() or ["CV"]
    name = str(pattern).replace("{last}", words[-1]).replace("{first}", "_".join(words[:-1]) or words[-1])
    return re.sub(r'[<>:"/\\|?*\s]+', "_", name)


def spelling(school: dict, texts: list[str]) -> list[str]:
    """拼写跟着目标国家走。"""
    country = str(school.get("country", "")).upper()
    want = 1 if country in {"US", "USA"} else 0 if country in {"UK", "GB", "AU", "NZ", "IE"} else None
    if want is None:
        return []
    body = " ".join(texts).lower()
    return [f"{pair[1 - want]} → {pair[want]}" for pair in SPELLING if re.search(rf"\b{pair[1 - want]}\b", body)]


def compare(school: dict, facts: dict) -> list[dict]:
    """逐条核对。facts：pages、mb、stem、sections（类型列表）、referees（人数）、style、has_pdf、has_docx、spelling。"""
    rules(school)
    style, rows = facts["style"], []
    margin = f"{style['margin'] / INCH:.2f} 英寸（{style['margin'] / 10:.1f} 厘米）"
    now = {
        "cv": "", "max_pages": f"{facts['pages']} 页" if facts["pages"] else "没出 PDF，请自己数", "paper": style["paper"], "font": style["font"],
        "font_size": f"{style['size']:g} 号", "margin_in": margin, "line_spacing": f"{style['line']:g} 倍" if style["line"] else "单倍左右",
        "sections": "、".join(SECTION_NAMES.get(s, s) for s in facts["sections"]), "referees": f"CV 上列了 {facts['referees']} 位" if facts["referees"] else "没写在 CV 上",
        "format": "、".join(k for k, ok in (("PDF", facts["has_pdf"]), ("Word", facts["has_docx"])) if ok), "file_size_mb": f"{facts['mb']:.1f} MB",
        "file_name": facts["stem"], "template": "用的是本 Skill 的版式", "other": "",
    }
    for need in school.get("requirements", []):
        rule, level, value = need["rule"], need["level"], need.get("value")
        mine, state = now[rule], "符合"
        if level == "没写":
            state = "按默认" if rule not in {"cv", "referees", "other", "template"} else "自己确认"
        elif level == "没查到" or value is None:
            state = "自己确认"
        elif rule == "cv":
            mine, state = ("别上传这份 CV", "不符合") if value == "not_wanted" else ("已准备好", "符合")
        elif rule == "max_pages":
            state = "自己确认" if not facts["pages"] else "符合" if facts["pages"] <= value else "不符合"
        elif rule == "sections":
            lost = [SECTION_NAMES.get(s, s) for s in value if s not in facts["sections"]]
            if lost:
                mine, state = f"没有：{'、'.join(lost)}", "不符合" if level == "必须" else "自己确认"
        elif rule == "referees":
            if value.get("on_cv"):
                state = "符合" if facts["referees"] >= value.get("count", 1) else "不符合"
            else:
                mine, state = f"另外准备 {value.get('count', 2)} 位，先征得同意", "自己确认"
        elif rule == "format":
            state = "符合" if str(value).lower() in now["format"].lower() else "不符合"
        elif rule == "file_size_mb":
            state = "符合" if facts["mb"] <= float(value) else "不符合"
        elif rule == "template":
            mine, state = "学校有自己的模板，要把内容搬进去", "自己确认"
        says = need.get("says") or {"没写": "官网没写。", "没查到": "页面打不开或没找到，请自己看一眼。"}.get(level, "")
        rows.append({"name": NAMES[rule], "says": says, "level": level, "mine": mine or "看学校的说明", "state": state, "source": need.get("source", "")})
    if facts["spelling"]:
        rows.append({"name": "拼写", "says": "跟着目标国家的习惯。", "level": "建议", "mine": "；".join(facts["spelling"]), "state": "自己确认", "source": ""})
    return rows


CSS = """
body { margin: 0; background: #e6e6e6; color: #000; font: 15px/1.6 "Microsoft YaHei", "PingFang SC", sans-serif; }
main { max-width: 1080px; margin: 32px auto; background: #fff; padding: 44px 48px 52px; box-shadow: 0 1px 3px rgba(0,0,0,.14); }
h1 { font-size: 24px; margin: 0 0 4px; } h2 { font-size: 17px; margin: 34px 0 10px; } p { margin: 0 0 4px; color: #444; }
table { width: 100%; border-collapse: collapse; } th, td { text-align: left; vertical-align: top; padding: 9px 12px 9px 0; border-bottom: 1px solid #ccc; }
th { border-bottom: 1.5px solid #000; font-weight: 700; white-space: nowrap; } td:first-child { font-weight: 700; white-space: nowrap; }
.no { font-weight: 700; } .no::before { content: "✕ "; } .yes::before { content: "✓ "; } .ask::before { content: "○ "; }
.state { white-space: nowrap; } a { color: #000; }
@media print { body { background: #fff; } main { margin: 0; padding: 0; box-shadow: none; max-width: none; } }
"""


def link(url: str) -> str:
    if not url.startswith("http"):
        return "—"
    return f'<a href="{html.escape(url, quote=True)}" target="_blank" rel="noreferrer">{html.escape(urlsplit(url).hostname or url)}</a>'


def sheet(school: dict, rows: list[dict]) -> str:
    esc = html.escape
    title = f"{school['name']['zh']}　{school['program']['zh']}"
    out = [f"<h1>{esc(title)}</h1><p>学术 CV 要求核对表</p>",
           f"<p>入学年份：{esc(str(school.get('entry', '没写')))}　查询日期：{esc(str(school.get('checked', '没写')))}　要求每年会变，提交前一天再看一次官网。</p>",
           "<h2>学校的要求</h2><table><tr><th>项目</th><th>学校怎么写</th><th>级别</th><th>你的 CV</th><th>结果</th><th>出处</th></tr>"]
    for row in rows:
        kind = {"符合": "yes", "不符合": "no"}.get(row["state"], "ask")
        out.append(f"<tr><td>{esc(row['name'])}</td><td>{esc(row['says'])}</td><td>{esc(row['level'])}</td><td>{esc(row['mine'])}</td>"
                   f'<td class="state {kind}">{esc(row["state"])}</td><td>{link(row["source"])}</td></tr>')
    out.append("</table>")
    if school.get("fit"):
        out.append("<h2>对方看重什么，你有什么</h2><table><tr><th>看重</th><th>你的依据</th><th>写在哪</th><th>出处</th></tr>")
        for fit in school["fit"]:
            out.append(f"<tr><td>{esc(fit.get('wants', ''))}</td><td>{esc(fit.get('evidence', ''))}</td><td>{esc(fit.get('where', ''))}</td><td>{link(fit.get('source', ''))}</td></tr>")
        out.append("</table>")
    return (f'<!doctype html><html lang="zh"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f"<title>{esc(title)} 要求核对表</title><style>{CSS}</style></head><body><main>{''.join(out)}</main></body></html>")


def folder(out: Path, school: dict) -> Path:
    name = f"{school['name']['zh']}_{school['program']['zh']}"
    return out / re.sub(r'[<>:"/\\|?*\s]+', "_", name)
