"""把 docs/ 下的 Markdown 文档转成 Word（.docx），方便成员 3 直接并入技术报告。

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
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor, Cm

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
DEFAULT = ["策略规则卡.md", "策略章节初稿.md", "成员1工作计划与交付清单.md",
           "回测配置说明.md", "项目实施与技术报告.md",
           "回测配置说明.md"]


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


def convert(md_path: Path) -> Path:
    lines = md_path.read_text(encoding="utf-8").splitlines()
    doc = Document()
    sec = doc.sections[0]
    sec.left_margin = sec.right_margin = Cm(2.4)

    style = doc.styles["Normal"]
    style.font.name = "微软雅黑"
    style.font.size = Pt(10.5)

    title_done = False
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
                p = doc.add_paragraph()
                sizes = {2: 14.5, 3: 12.5, 4: 11.5}
                r = p.add_run(text)
                _set_cn_font(r, size=sizes.get(level, 11), bold=True,
                             color=RGBColor(0x1F, 0x3B, 0x57) if level <= 3 else None)
                p.paragraph_format.space_before = Pt(12 if level == 2 else 8)
                p.paragraph_format.space_after = Pt(5)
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
            p = doc.add_paragraph(style="List Bullet" if m.group(2) in "-*" else "List Number")
            p.paragraph_format.left_indent = Cm(0.6 + 0.5 * indent)
            p.paragraph_format.space_after = Pt(2)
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
                    p_cap = doc.add_paragraph()
                    p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    r = p_cap.add_run(cap)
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
