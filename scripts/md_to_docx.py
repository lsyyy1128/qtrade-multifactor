"""把 docs/ 下的 Markdown 文档转成 Word（.docx），用于报告编辑和归档。

    python scripts/md_to_docx.py            # 转换 docs/*.md 中指定的三份
    python scripts/md_to_docx.py a.md b.md  # 转换指定文件

支持：# ~ #### 标题、段落、- / 1. 列表、| 表格 |、**加粗**、`代码`、> 引用、```代码块```。
刻意保持简单：只做排版转换，不做内容加工。
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor, Cm

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
DEFAULT = ["策略规则卡.md", "回测配置说明.md", "数据说明与数据质量报告.md",
           "模型卡.md", "决策记录.md", "实验研究_v2.md", "验收矩阵.md"]

# 标题样式：(字号, 颜色, 段前, 段后)，对应 Markdown 的 ## / ### / ####
HEADING_SPEC = {
    1: (16.0, RGBColor(0x1F, 0x3B, 0x57), 14, 6),
    2: (13.0, RGBColor(0x1F, 0x3B, 0x57), 10, 4),
    3: (11.5, RGBColor(0x33, 0x33, 0x33), 8, 3),
}


def _set_cn_font(run, name: str = "微软雅黑", size: float | None = None,
                 bold: bool | None = None, color: RGBColor | None = None):
    run.font.name = name
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name)
    if size:
        run.font.size = Pt(size)
    if bold is not None:
        run.font.bold = bold
    if color is not None:
        run.font.color.rgb = color


def _add_rich_text(par, text: str, size: float = 10.5):
    """处理 **加粗** 与 `代码`。"""
    tokens = re.split(r"(\*\*[^*]+\*\*|`[^`]+`)", text)
    for tok in tokens:
        if not tok:
            continue
        if tok.startswith("**") and tok.endswith("**"):
            r = par.add_run(tok[2:-2])
            _set_cn_font(r, size=size, bold=True)
        elif tok.startswith("`") and tok.endswith("`"):
            r = par.add_run(tok[1:-1])
            _set_cn_font(r, name="Consolas", size=size - 0.5, color=RGBColor(0xB0, 0x3A, 0x2E))
        else:
            r = par.add_run(tok)
            _set_cn_font(r, size=size)


def _setup_page(doc) -> None:
    """A4 纸 + 常规页边距（Word 默认模板是 Letter，国内交付须改 A4）。"""
    for sec in doc.sections:
        sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
        sec.left_margin = sec.right_margin = Cm(2.3)
        sec.top_margin, sec.bottom_margin = Cm(2.3), Cm(2.0)


def _setup_heading_styles(doc) -> None:
    """把 Heading 1/2/3 建成真实样式，Word 导航窗格与目录域才能识别章节。"""
    for lvl, (size, color, before, after) in HEADING_SPEC.items():
        st = doc.styles[f"Heading {lvl}"]
        st.font.name = "微软雅黑"
        st.font.size = Pt(size)
        st.font.bold = True
        st.font.color.rgb = color
        rpr = st.element.get_or_add_rPr()
        rf = rpr.find(qn("w:rFonts"))
        if rf is None:
            rf = OxmlElement("w:rFonts")
            rpr.append(rf)
        for attr in ("w:ascii", "w:hAnsi", "w:eastAsia"):
            rf.set(qn(attr), "微软雅黑")
        st.paragraph_format.space_before = Pt(before)
        st.paragraph_format.space_after = Pt(after)
        st.paragraph_format.keep_with_next = True


def _field_run(par, code: str, size: float = 9) -> None:
    """插入一个 Word 域（PAGE / NUMPAGES）。"""
    run = par.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = f" {code} "
    sep = OxmlElement("w:fldChar")
    sep.set(qn("w:fldCharType"), "separate")
    text = OxmlElement("w:t")
    text.text = "1"
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    for node in (begin, instr, sep, text, end):
        run._r.append(node)
    _set_cn_font(run, size=size)


def add_page_number(doc, prefix: str = "第 ", mid: str = " 页 / 共 ", suffix: str = " 页") -> None:
    """页脚居中页码：第 X 页 / 共 Y 页（幂等，可重复调用）。"""
    for sec in doc.sections:
        foot = sec.footer.paragraphs[0]
        for r in list(foot.runs):
            r._r.getparent().remove(r._r)
        foot.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _set_cn_font(foot.add_run(prefix), size=9)
        _field_run(foot, "PAGE")
        _set_cn_font(foot.add_run(mid), size=9)
        _field_run(foot, "NUMPAGES")
        _set_cn_font(foot.add_run(suffix), size=9)


def _repeat_header(table) -> None:
    """表头行设为跨页重复（长表翻页后仍能看懂列含义）。"""
    tr = table.rows[0]._tr
    trPr = tr.get_or_add_trPr()
    if trPr.find(qn("w:tblHeader")) is None:
        trPr.append(OxmlElement("w:tblHeader"))


def convert(md_path: Path) -> Path:
    lines = md_path.read_text(encoding="utf-8").splitlines()
    doc = Document()
    _setup_page(doc)

    style = doc.styles["Normal"]
    style.font.name = "微软雅黑"
    style.font.size = Pt(10.5)
    _setup_heading_styles(doc)

    title_done = False
    fig_no = 0
    i = 0
    while i < len(lines):
        line = lines[i].rstrip()

        # 代码块
        if line.startswith("```"):
            i += 1
            buf = []
            while i < len(lines) and not lines[i].startswith("```"):
                buf.append(lines[i])
                i += 1
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.6)
            p.paragraph_format.space_after = Pt(6)
            r = p.add_run("\n".join(buf))
            _set_cn_font(r, name="Consolas", size=9, color=RGBColor(0x33, 0x33, 0x33))
            i += 1
            continue

        # 表格
        if line.startswith("|") and i + 1 < len(lines) and set(lines[i + 1].replace("|", "").strip()) <= set("-: "):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            header = rows[0]
            body = [r for r in rows[2:]] if len(rows) > 2 else []
            table = doc.add_table(rows=1, cols=len(header))
            table.style = "Light Grid Accent 1"
            table.alignment = WD_TABLE_ALIGNMENT.CENTER
            for j, cell in enumerate(table.rows[0].cells):
                cell.text = ""
                par = cell.paragraphs[0]
                _add_rich_text(par, header[j], size=9.5)
                for run in par.runs:
                    run.font.bold = True
            for row in body:
                cells = table.add_row().cells
                for j in range(min(len(row), len(header))):
                    cells[j].text = ""
                    _add_rich_text(cells[j].paragraphs[0], row[j], size=9)
            _repeat_header(table)
            doc.add_paragraph().paragraph_format.space_after = Pt(2)
            continue

        # 标题
        m = re.match(r"^(#{1,4})\s+(.*)$", line)
        if m:
            level = len(m.group(1))
            text = m.group(2)
            if not title_done and level == 1:
                p = doc.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                r = p.add_run(text)
                _set_cn_font(r, size=18, bold=True)
                p.paragraph_format.space_after = Pt(10)
                title_done = True
            else:
                # ## -> Heading 1，### -> Heading 2，#### -> Heading 3
                hlevel = min(3, max(1, level - 1))
                p = doc.add_paragraph(style=f"Heading {hlevel}")
                size, color, _, _ = HEADING_SPEC[hlevel]
                r = p.add_run(text)
                _set_cn_font(r, size=size, bold=True, color=color)
            i += 1
            continue

        # 分隔线
        if re.match(r"^\s*---+\s*$", line):
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(2)
            r = p.add_run("─" * 40)
            _set_cn_font(r, size=8, color=RGBColor(0xBB, 0xBB, 0xBB))
            i += 1
            continue

        # 引用
        if line.startswith(">"):
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.5)
            _add_rich_text(p, line.lstrip("> "), size=9.5)
            for run in p.runs:
                run.font.color.rgb = RGBColor(0x55, 0x55, 0x55)
            i += 1
            continue

        # 列表
        m = re.match(r"^(\s*)([-*]|\d+\.)\s+(.*)$", line)
        if m:
            indent = len(m.group(1)) // 2
            ordered = m.group(2) not in "-*"
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.6 + 0.5 * indent)
            p.paragraph_format.space_after = Pt(2)
            if ordered:
                prefix = p.add_run(f"{m.group(2)} ")
                prefix.font.name = "微软雅黑"
                prefix.font.size = Pt(10.5)
                p.paragraph_format.first_line_indent = Cm(-0.6)
            else:
                p.style = doc.styles["List Bullet"]
            _add_rich_text(p, m.group(3))
            i += 1
            continue

        # 图片：![说明](相对路径)
        m = re.match(r"^!\[(.*?)\]\((.+?)\)\s*$", line)
        if m:
            cap, rel = m.group(1), m.group(2)
            img = (md_path.parent / rel).resolve()
            if img.exists():
                p_img = doc.add_paragraph()
                p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p_img.add_run().add_picture(str(img), width=Cm(15.2))
                if cap:
                    # 图片自动编号：题注已自带“图 N”的保持原样，否则补编号
                    if re.match(r"^图\s*\d", cap):
                        label = cap
                    else:
                        fig_no += 1
                        label = f"图 {fig_no}　{cap}"
                    p_cap = doc.add_paragraph()
                    p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    r = p_cap.add_run(label)
                    _set_cn_font(r, size=9, color=RGBColor(0x66, 0x66, 0x66))
                    p_cap.paragraph_format.space_after = Pt(10)
            i += 1
            continue

        # 空行 / 普通段落
        if not line.strip():
            i += 1
            continue
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(5)
        p.paragraph_format.line_spacing = 1.35
        _add_rich_text(p, line)
        i += 1

    add_page_number(doc)
    out = md_path.with_suffix(".docx")
    doc.save(out)
    return out


def main() -> int:
    args = sys.argv[1:]
    targets = [Path(a) for a in args] if args else [DOCS / n for n in DEFAULT]
    for t in targets:
        if not t.exists():
            print(f"跳过（不存在）：{t}")
            continue
        out = convert(t)
        print(f"已生成：{out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
