"""构建 v2 技术部分报告。"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs" / "量化交易系统技术部分报告_v2.docx"
ANALYSIS = ROOT / "output" / "analysis_v2"
BLACK = RGBColor(0, 0, 0)
DARK_BLUE = "24465A"
LIGHT_BLUE = "EAF1F5"
LIGHT_GRAY = "D9D9D9"


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _set_run_font(run, name: str = "微软雅黑", size: float | None = None,
                  bold: bool | None = None, color=BLACK) -> None:
    run.font.name = name
    run._element.get_or_add_rPr().rFonts.set(qn("w:ascii"), name)
    run._element.get_or_add_rPr().rFonts.set(qn("w:hAnsi"), name)
    run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), name)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    run.font.color.rgb = color


def _style_document(doc: Document) -> None:
    section = doc.sections[0]
    section.top_margin = Cm(2.2)
    section.bottom_margin = Cm(2.0)
    section.left_margin = Cm(2.3)
    section.right_margin = Cm(2.0)

    normal = doc.styles["Normal"]
    normal.font.name = "微软雅黑"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
    normal.font.size = Pt(10.5)
    normal.paragraph_format.line_spacing = 1.45
    normal.paragraph_format.space_after = Pt(6)

    for name, size, before, after in [
        ("Title", 24, 0, 12),
        ("Heading 1", 17, 16, 8),
        ("Heading 2", 13.5, 12, 6),
        ("Heading 3", 11.5, 8, 4),
    ]:
        style = doc.styles[name]
        style.font.name = "微软雅黑"
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = BLACK
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)
        style.paragraph_format.keep_with_next = True
    title_pr = doc.styles["Title"]._element.get_or_add_pPr()
    for border in list(title_pr.findall(qn("w:pBdr"))):
        title_pr.remove(border)


def _paragraph(doc: Document, text: str, bold_prefix: str | None = None,
               align=WD_ALIGN_PARAGRAPH.JUSTIFY) -> None:
    p = doc.add_paragraph()
    p.alignment = align
    p.paragraph_format.first_line_indent = Cm(0.74)
    if bold_prefix and text.startswith(bold_prefix):
        r1 = p.add_run(bold_prefix)
        _set_run_font(r1, bold=True)
        r2 = p.add_run(text[len(bold_prefix):])
        _set_run_font(r2)
    else:
        run = p.add_run(text)
        _set_run_font(run)


def _bullet(doc: Document, text: str) -> None:
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.space_after = Pt(3)
    run = p.add_run(text)
    _set_run_font(run)


def _shade(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def _set_cell_text(cell, text: str, bold: bool = False,
                   color=BLACK, size: float = 9.5,
                   align=WD_ALIGN_PARAGRAPH.LEFT) -> None:
    cell.text = ""
    p = cell.paragraphs[0]
    p.alignment = align
    p.paragraph_format.space_after = Pt(2)
    run = p.add_run(str(text))
    _set_run_font(run, size=size, bold=bold, color=color)
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER


def _table(doc: Document, headers: list[str], rows: list[list[str]],
           widths: list[float] | None = None) -> None:
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"
    table.autofit = False
    if widths:
        for idx, width in enumerate(widths):
            for cell in table.columns[idx].cells:
                cell.width = Cm(width)
    for idx, header in enumerate(headers):
        cell = table.rows[0].cells[idx]
        _shade(cell, DARK_BLUE)
        _set_cell_text(cell, header, bold=True, color=RGBColor(255, 255, 255),
                       align=WD_ALIGN_PARAGRAPH.CENTER)
        cell.paragraphs[0].paragraph_format.keep_with_next = True
    header_tr_pr = table.rows[0]._tr.get_or_add_trPr()
    repeat = OxmlElement("w:tblHeader")
    repeat.set(qn("w:val"), "true")
    header_tr_pr.append(repeat)
    for row_idx, row in enumerate(rows):
        table_row = table.add_row()
        tr_pr = table_row._tr.get_or_add_trPr()
        cant_split = OxmlElement("w:cantSplit")
        tr_pr.append(cant_split)
        cells = table_row.cells
        for col_idx, value in enumerate(row):
            cell = cells[col_idx]
            if row_idx % 2 == 1:
                _shade(cell, LIGHT_BLUE)
            align = WD_ALIGN_PARAGRAPH.CENTER if col_idx > 0 else WD_ALIGN_PARAGRAPH.LEFT
            _set_cell_text(cell, value, align=align)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def _caption(doc: Document, text: str) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(8)
    run = p.add_run(text)
    _set_run_font(run, size=9, color=RGBColor(80, 80, 80))


def _figure(doc: Document, path: Path, caption: str, width: float = 16.2) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    run.add_picture(str(path), width=Cm(width))
    _caption(doc, caption)


def _code(doc: Document, text: str) -> None:
    for line in text.strip("\n").splitlines():
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Cm(0.5)
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = 1.0
        run = p.add_run(line if line else " ")
        _set_run_font(run, name="Consolas", size=8.5)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def _keep_only_cover_page_break(doc: Document) -> None:
    breaks = doc.element.body.xpath('.//w:br[@w:type="page"]')
    for br in breaks[1:]:
        paragraph = br.getparent()
        if paragraph is not None:
            parent = paragraph.getparent()
            if parent is not None:
                parent.remove(paragraph)


def _pct(value: float, digits: int = 2) -> str:
    return f"{value * 100:.{digits}f}%"


def build() -> Path:
    metrics = _load_json(ROOT / "output" / "metrics.json")
    recheck = _load_json(ROOT / "data" / "manifests" / "reproduction_check.json")
    final_eval = _load_json(ANALYSIS / "最终稳健版" / "优胜方案指标.json")
    attribution = _load_json(ANALYSIS / "最终稳健版" / "收益归因.json")
    bootstrap = _load_json(ANALYSIS / "最终稳健版" / "Bootstrap.json")
    raw_ic = pd.read_csv(ANALYSIS / "因子诊断" / "原始因子IC检验.csv")
    orth_ic = pd.read_csv(ANALYSIS / "因子诊断" / "正交化因子IC检验.csv")
    corr = pd.read_csv(ANALYSIS / "因子诊断" / "因子平均相关系数.csv", index_col=0)
    vif = pd.read_csv(ANALYSIS / "因子诊断" / "因子VIF.csv", index_col=0)
    experiments = pd.read_csv(ANALYSIS / "策略实验" / "样本内策略实验.csv")
    cost_stress = pd.read_csv(ANALYSIS / "最终稳健版" / "成本压力测试.csv")

    doc = Document()
    _style_document(doc)
    doc.core_properties.title = "量化交易系统技术部分报告"
    doc.core_properties.subject = "多因子选股、趋势择时、回测与实验研究"
    doc.core_properties.author = "量化交易课程项目组"

    title = doc.add_paragraph(style="Title")
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_before = Pt(80)
    run = title.add_run("量化交易系统技术部分报告")
    _set_run_font(run, size=24, bold=True)

    subtitle = doc.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = subtitle.add_run("多因子选股与趋势择时 v2")
    _set_run_font(run, size=14, bold=False, color=RGBColor(70, 70, 70))

    cover = doc.add_table(rows=4, cols=2)
    cover.alignment = WD_TABLE_ALIGNMENT.CENTER
    cover.autofit = False
    cover_data = [
        ("项目类型", "A 股多因子选股与趋势择时"),
        ("回测区间", "2018-01-01 至 2026-11-28"),
        ("基准", "沪深 300 价格指数"),
        ("报告日期", "2026-12-01"),
    ]
    for idx, (key, value) in enumerate(cover_data):
        _set_cell_text(cover.rows[idx].cells[0], key, bold=True, size=10.5)
        _set_cell_text(cover.rows[idx].cells[1], value, size=10.5)
        cover.rows[idx].cells[0].width = Cm(4.5)
        cover.rows[idx].cells[1].width = Cm(9)

    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    doc.add_heading("摘要", level=1)
    _paragraph(
        doc,
        "本报告实现一个使用 A 股日频数据的多因子选股与趋势择时回测系统。系统采用低换手和低波动因子进行横截面打分，每 20 个交易日选取前 30 只股票等权持有，并使用沪深 300 的 MA60 趋势状态控制股票总仓位。信号在 T 日收盘生成，订单在 T+1 日开盘撮合，交易成本、100 股整手、停牌和涨跌停约束均进入回测。",
    )
    _paragraph(
        doc,
        "最终正式版本为 multifactor-liquidity300-v2-robust。全样本累计收益 23.00%，年化收益 2.45%，最大回撤 -15.75%，夏普比率 0.09。同期沪深 300 累计收益 -0.60%，最大回撤 -45.60%。策略的主要价值是降低回撤，而不是提供稳定高收益。",
    )
    _paragraph(
        doc,
        "本报告进一步完成 11 组增强实验。正交化双低反转方案的样本内夏普提高到 0.42，但样本外年化收益为 -2.10%；加入连续方向仓位和波动率目标后，样本外年化收益仍为 -0.10%。因此最终没有采用样本内最优的复杂策略，而是保留经过样本外验证的简单稳健版本。",
    )

    doc.add_heading("核心结论", level=1)
    _table(
        doc,
        ["结论", "证据"],
        [
            ["低换手因子最稳定", "IC 均值 0.1277，IC_IR 0.5581，p 值 0.000052"],
            ["低波动与低换手存在共线性", "平均相关系数 0.786，VIF 约 2.63"],
            ["正交化不必然改善预测", "低波动 IC_IR 从 0.429 降至 0.063"],
            ["复杂策略样本外失效", "正交反转样本外年化 -2.10%"],
            ["正式版本保留简单规则", "样本外年化 1.27%，最大回撤 -10.11%"],
            ["收益显著性仍不足", "CAPM Alpha p 值 0.340，Bootstrap 区间包含 0"],
        ],
        widths=[6.3, 10.0],
    )

    doc.add_heading("第一章 项目背景与任务", level=1)
    doc.add_heading("1.1 研究问题", level=2)
    _paragraph(
        doc,
        "多因子模型是量化选股的基础工具，但因子有效性会受到市场风格、数据口径、交易摩擦和过拟合影响。本项目不只追求样本内高收益，而是验证从因子构造、预处理、回测、样本外检验到压力测试的完整流程。",
    )
    doc.add_heading("1.2 项目目标", level=2)
    for text in [
        "实现包含数据接入、因子计算、信号生成、回测、指标与图表输出的真实系统。",
        "严格区分样本内和样本外，所有选参只使用样本内结果。",
        "检验因子显著性、共线性、正交化和市场阶段稳定性。",
        "在相同数据快照下完整复跑，并验证结果文件逐字节一致。",
    ]:
        _bullet(doc, text)

    doc.add_heading("第二章 数据与系统设计", level=1)
    doc.add_heading("2.1 数据来源与快照", level=2)
    _table(
        doc,
        ["项目", "内容"],
        [
            ["数据源", "东方财富公开日线接口"],
            ["股票数量", "5040"],
            ["交易日数量", "2892"],
            ["数据区间", "2015-01-05 至 2026-11-27"],
            ["复权方式", "后复权，并用快照端点价格做常数缩放"],
            ["基准", "沪深 300 价格指数"],
            ["缓存格式", "data/processed/market.pkl"],
        ],
        widths=[4.5, 11.5],
    )
    _paragraph(
        doc,
        "价格缩放只用于让 100 股整手约束落在近似真实价位，不改变收益率。严格逐日历史回放应保存每日原始价格和复权因子，本报告已把这一口径限制列入风险说明。",
    )
    doc.add_heading("2.2 系统架构", level=2)
    _table(
        doc,
        ["层级", "主要职责", "代码位置"],
        [
            ["数据层", "下载、缓存、面板对齐、缺失处理", "qtrade/data/"],
            ["因子层", "动量、反转、低波动、低换手和预处理", "qtrade/factors/"],
            ["策略层", "股票池、打分、选股、择时、权重", "qtrade/strategy/"],
            ["回测层", "T+1 撮合、费用、整手、净值和交易记录", "qtrade/engine/"],
            ["分析层", "指标、图表、因子检验和报告生成", "qtrade/analytics/"],
            ["实验层", "正交化、方向仓位、压力测试和归因", "scripts/analysis_v2.py"],
        ],
        widths=[3.0, 8.0, 5.0],
    )
    doc.add_heading("2.3 项目形态", level=2)
    _paragraph(
        doc,
        "项目采用命令行程序和独立研究脚本形态，符合作业允许的命令行或桌面程序形式。本版本暂未建设 Web 参数平台和 SQLite 数据库，相关模块列为后续扩展，不在报告中冒充已实现功能。",
    )

    doc.add_heading("第三章 因子体系与预处理", level=1)
    doc.add_heading("3.1 六大因子类别", level=2)
    _table(
        doc,
        ["类别", "经济含义", "本项目处理"],
        [
            ["价值", "价格相对基本面是否便宜", "检验 EP、BP；数据覆盖率仅 4.12%，不进入最终策略"],
            ["成长", "营收和利润增长", "缺少带公告日期的全市场财务数据，暂不实现"],
            ["质量", "盈利能力、现金流和资产质量", "缺少 Point-in-Time 财务数据，暂不实现"],
            ["动量与反转", "价格趋势延续或短期均值回复", "最终权重为 0；作为实验因子检验"],
            ["波动率", "风险水平和低波动溢价", "最终启用，60 日年化波动率取负"],
            ["流动性", "交易拥挤度和换手风险", "最终启用，20 日平均换手率取负"],
        ],
        widths=[3.2, 6.4, 7.3],
    )
    _paragraph(
        doc,
        "报告完整解释六类因子，但只有数据可靠且样本内有效的因子进入最终模型。这样处理比为了覆盖类别而使用严重缺失或存在未来信息的字段更可信。",
    )
    doc.add_heading("3.2 因子预处理", level=2)
    for text in [
        "缺失值：停牌和没有行情记录的单元格保留为空，不做前向填充。",
        "缩尾：横截面双侧各 1% 去极值，降低异常值对排序的影响。",
        "中心化与标准化：使用横截面 Z-score，消除量纲并围绕均值中心化。",
        "正交化：按固定顺序做横截面线性残差化，剥离后续因子可由前序因子解释的部分。",
        "行业中心化：由于缺少历史行业归属，本版本不实现；仅当前行业映射会引入时点偏差，因此不采用。",
    ]:
        _bullet(doc, text)
    _paragraph(
        doc,
        "综合得分为各启用因子标准化值乘以权重后求和。零权重因子不参与打分，也不通过有效性掩码影响股票池。该逻辑由 tests/test_factor_validity.py 回归测试。",
    )

    doc.add_heading("3.3 因子检验", level=2)
    raw_rows = []
    for _, row in raw_ic.iterrows():
        raw_rows.append([
            str(row["因子"]),
            f"{row['IC均值']:.4f}",
            f"{row['IC_IR']:.4f}",
            f"{row['t值']:.2f}",
            f"{row['p值']:.6f}",
        ])
    _table(
        doc,
        ["因子", "IC 均值", "IC_IR", "t 值", "p 值"],
        raw_rows,
        widths=[4.2, 3.0, 3.0, 2.6, 4.0],
    )
    _paragraph(
        doc,
        "低换手、低波动和 20 日反转在样本内均显著为正。IC_IR 衡量 IC 的稳定性，p 值用于检验 IC 均值是否显著不为零。显著性不能替代经济逻辑，因子是否进入模型还需结合覆盖率、换手成本和样本外表现。",
    )

    doc.add_heading("第四章 最终策略与回测实现", level=1)
    doc.add_heading("4.1 正式策略规则", level=2)
    _table(
        doc,
        ["模块", "规则"],
        [
            ["股票池", "每期按过去 60 日平均成交额取前 300 名；上市满 250 日；非停牌；日均成交额不低于 3000 万元"],
            ["因子", "20 日平均换手率取负 0.5；60 日年化波动率取负 0.5"],
            ["选股", "综合得分前 30 名，等权，单票权重上限 8%"],
            ["择时", "沪深 300 收盘价高于 MA60 且 MA60 上行时满仓，否则空仓"],
            ["调仓", "每 20 个交易日"],
            ["成交", "T 日收盘生成信号，T+1 日开盘成交"],
            ["成本", "佣金 0.025%，最低 5 元；印花税 0.05%；过户费 0.001%；滑点 0.1%"],
            ["不可成交", "停牌不交易；涨停不买；跌停不卖"],
        ],
        widths=[3.1, 13.2],
    )
    doc.add_heading("4.2 防止未来函数", level=2)
    for text in [
        "滚动和 shift 只向历史方向取数，不使用中心化窗口。",
        "T 日收盘生成信号，T+1 日开盘成交。",
        "样本外只用于参数冻结后的最终检验，不参与因子和参数选择。",
        "数据截断检验把行情截断到第 i 日重算信号，已验证权重一致。",
    ]:
        _bullet(doc, text)
    doc.add_heading("4.3 回测流程", level=2)
    _code(
        doc,
        """
dates -> eligible universe -> factor panels
      -> winsorize -> z-score -> weighted score
      -> top N holdings -> timing exposure
      -> next-day open execution
      -> commission / tax / transfer fee / slippage
      -> daily NAV -> metrics -> charts -> report
        """,
    )
    _figure(doc, ROOT / "output" / "nav_compare.png", "图 4-1  策略与沪深 300 归一化净值")
    _paragraph(
        doc,
        "策略净值与基准均从 1.0 起算。策略曲线在多数下跌阶段更平稳，但上涨阶段因趋势过滤和较低平均仓位而落后。回撤优势来自长期空仓和低波动选股，而不是高收益选股。",
    )

    doc.add_heading("第五章 基准回测结果", level=1)
    full = metrics["full"]
    ins = metrics["in_sample"]
    oos = metrics["out_sample"]
    _table(
        doc,
        ["区间", "对象", "累计收益", "年化收益", "最大回撤", "夏普"],
        [
            ["全样本", "策略", _pct(full["strategy"]["total_return"]), _pct(full["strategy"]["cagr"]),
             _pct(full["strategy"]["max_drawdown"]), f"{full['strategy']['sharpe']:.2f}"],
            ["全样本", "沪深 300", _pct(full["benchmark"]["total_return"]), _pct(full["benchmark"]["cagr"]),
             _pct(full["benchmark"]["max_drawdown"]), f"{full['benchmark']['sharpe']:.2f}"],
            ["样本内", "策略", _pct(ins["strategy"]["total_return"]), _pct(ins["strategy"]["cagr"]),
             _pct(ins["strategy"]["max_drawdown"]), f"{ins['strategy']['sharpe']:.2f}"],
            ["样本外", "策略", _pct(oos["strategy"]["total_return"]), _pct(oos["strategy"]["cagr"]),
             _pct(oos["strategy"]["max_drawdown"]), f"{oos['strategy']['sharpe']:.2f}"],
        ],
        widths=[2.4, 2.4, 3.0, 3.0, 2.9, 2.4],
    )
    _paragraph(
        doc,
        "全样本收益高于基准，但年化收益只有 2.45%，绝对收益水平有限。最大回撤从基准的 -45.60% 降到 -15.75%，说明策略主要通过降低风险暴露获得相对优势。",
    )
    _paragraph(
        doc,
        "样本外累计收益 4.84%，年化 1.27%，仅略高于基准。样本外年化超额为 0.09%，信息比率为负，说明选股超额在样本外明显衰减。风险控制特征仍然存在，但收益优势不稳定。",
    )
    _figure(doc, ROOT / "output" / "drawdown.png", "图 5-1  策略与基准回撤")
    _paragraph(
        doc,
        "基准在 2021 至 2024 年经历长期深回撤，策略的 MA60 趋势过滤多次降低仓位，因此回撤显著更浅。该规则对慢熊有效，但对无预警跳空下跌存在滞后。",
    )
    _figure(doc, ROOT / "output" / "annual_returns.png", "图 5-2  分年度收益对比")
    _paragraph(
        doc,
        "策略在 2018、2022 等下跌年份跑赢基准，在 2019、2020、2024 等上涨年份明显落后。收益形态与低波动、趋势降仓的设计一致，不能把它解释为全市场环境下的稳定高收益策略。",
    )

    doc.add_heading("第六章 增强实验与结果分析", level=1)
    doc.add_heading("6.1 实验设计", level=2)
    _paragraph(
        doc,
        "增强实验全部写入 output/analysis_v2，共 11 组样本内策略实验，覆盖正交化、20 日反转、持仓数量、调仓周期、连续方向仓位和波动率目标。选择规则在实验前固定：最大回撤优于 -20% 的方案中，按样本内夏普最高者进入样本外检验。",
    )
    top_experiments = experiments.head(8)
    exp_rows = []
    for _, row in top_experiments.iterrows():
        exp_rows.append([
            str(row["配置"]),
            _pct(row["样本内年化"]),
            f"{row['样本内夏普']:.2f}",
            _pct(row["样本内最大回撤"]),
        ])
    _table(
        doc,
        ["实验方案", "年化收益", "夏普", "最大回撤"],
        exp_rows,
        widths=[8.5, 3.0, 2.5, 3.2],
    )
    _figure(doc, ANALYSIS / "策略实验对比.png", "图 6-1  11 组策略实验的样本内夏普", width=14.0)
    _paragraph(
        doc,
        "正交化双低反转组合在样本内取得最高夏普，但持仓 20 只版本的最大回撤超过预设约束。按照预先规则，进入样本外检验的是持仓 30 只的正交双低反转方案。",
    )

    doc.add_heading("6.2 因子正交化结果", level=2)
    orth_rows = []
    raw_map = raw_ic.set_index("因子")
    orth_map = orth_ic.set_index("因子")
    for name in raw_map.index:
        orth_rows.append([
            str(name),
            f"{raw_map.loc[name, 'IC_IR']:.4f}",
            f"{orth_map.loc[name, 'IC_IR']:.4f}",
        ])
    _table(
        doc,
        ["因子", "原始 IC_IR", "正交化 IC_IR"],
        orth_rows,
        widths=[5.0, 4.2, 4.8],
    )
    _figure(doc, ANALYSIS / "因子正交化对比.png", "图 6-2  正交化前后 IC_IR 对比")
    _paragraph(
        doc,
        "低换手与低波动的平均相关系数为 0.786，VIF 均约 2.63。正交化后低波动的 IC_IR 从 0.429 降至 0.063，反转从 0.303 降至 0.104。残差化去除了部分共同收益信息，说明共线性并不等于无效。",
    )

    doc.add_heading("6.3 样本外失效", level=2)
    _table(
        doc,
        ["方案", "样本内年化", "样本外年化", "样本外回撤"],
        [
            ["正式稳健版", "3.37%", "1.27%", "-10.11%"],
            ["正交双低反转", "6.27%", "-2.10%", "-17.04%"],
            ["正交双低反转加波动目标", "3.36%", "-0.10%", "-10.30%"],
        ],
        widths=[7.2, 3.2, 3.2, 3.2],
    )
    _figure(doc, ANALYSIS / "样本外失效对照.png", "图 6-3  实验方案样本外失效对照")
    _paragraph(
        doc,
        "样本内提高夏普并没有转化为样本外收益。两个复杂方案都在 2023 年后的市场环境中失效，说明因子正交化和方向仓位对 2018 至 2022 年行情存在较强拟合。最终选择保留简单稳健版，是样本外证据支持的风险决策。",
    )

    doc.add_heading("第七章 压力测试与收益归因", level=1)
    doc.add_heading("7.1 交易成本压力", level=2)
    cost_rows = []
    for _, row in cost_stress.iterrows():
        cost_rows.append([
            str(int(row["成本倍数"])) + " 倍",
            _pct(row["样本内年化"]),
            _pct(row["样本内最大回撤"]),
            f"{row['样本内夏普']:.2f}",
        ])
    _table(
        doc,
        ["成本倍数", "年化收益", "最大回撤", "夏普"],
        cost_rows,
        widths=[3.4, 4.1, 4.1, 3.0],
    )
    _paragraph(
        doc,
        "成本从 1 倍提高到 5 倍后，样本内年化收益从 3.37% 降至 0.42%，夏普从 0.18 降至 -0.11。策略对交易摩擦敏感，扩大资金规模时必须重新评估冲击成本和容量。",
    )
    doc.add_heading("7.2 CAPM 与 Bootstrap", level=2)
    _table(
        doc,
        ["项目", "结果"],
        [
            ["年化 Alpha", _pct(attribution["年化Alpha"])],
            ["Beta", f"{attribution['Beta']:.3f}"],
            ["Alpha t 值", f"{attribution['Alpha_t值']:.3f}"],
            ["Alpha p 值", f"{attribution['Alpha_p值']:.3f}"],
            ["Bootstrap 年化收益 95% 区间",
             f"{_pct(bootstrap['年化收益95%区间'][0])} 至 {_pct(bootstrap['年化收益95%区间'][1])}"],
        ],
        widths=[7.0, 9.0],
    )
    _paragraph(
        doc,
        "CAPM Alpha 的 p 值为 0.340，无法在统计上拒绝零 Alpha。Bootstrap 年化收益区间包含零，说明当前结果不能排除运气成分。报告不把点估计直接解释为可持续超额收益。",
    )
    doc.add_heading("7.3 容量限制", level=2)
    _paragraph(
        doc,
        "当前回测以固定滑点近似交易摩擦，没有逐笔成交和盘口数据，无法精确计算市场冲击。策略平均仓位约 37%，持仓集中在流动性前 300 的股票，但资金规模放大后，整手、涨跌停、成交量和冲击成本会共同压缩容量。",
    )

    doc.add_heading("第八章 模型局限与失效场景", level=1)
    limitations = [
        ("残余幸存者偏差", "免费接口不能恢复已退市股票，动态股票池只消除了当前指数成分回溯偏差。"),
        ("历史 ST 标记缺失", "当前数据中的 is_st 全为零，无法还原历史 ST 状态切换。"),
        ("基准口径偏差", "个股使用后复权，基准为不含分红的价格指数，超额收益包含分红口径差。"),
        ("价格尺度近似", "整手规模使用快照端点价格校准，不是严格逐日价格尺度回放。"),
        ("因子覆盖不足", "PE/PB 覆盖率约 4.12%，成长和质量因子缺少 Point-in-Time 财务数据。"),
        ("冲击成本近似", "缺少逐笔和盘口数据，固定滑点无法精确描述大资金交易冲击。"),
        ("样本外 Alpha 衰减", "样本外年化超额仅 0.09%，策略的收益优势不稳定。"),
        ("过拟合风险", "11 组实验虽然使用样本内选择，但研究过程仍可能产生模型选择偏差。"),
    ]
    for title_text, body in limitations:
        _paragraph(doc, f"{title_text}：{body}")
    _paragraph(
        doc,
        "策略在长期慢熊中依靠趋势过滤降低回撤，但在快速跳空下跌、风格急剧切换和高成本环境中可能失效。正交化实验的样本外失败表明，提高样本内复杂度并不能替代稳健性验证。",
    )

    doc.add_heading("第九章 工程质量与可复现性", level=1)
    _paragraph(
        doc,
        "项目提供 12 项自动化测试，覆盖费用、指标、T+1 成交、涨停不可买、零权重因子、正交化和连续方向仓位。GitHub Actions 对每次提交执行语法检查、测试和结果文件 SHA256 校验。",
    )
    _table(
        doc,
        ["验证项", "结果"],
        [
            ["自动化测试", "12 项通过"],
            ["正式回测复跑", "两次输出统一换行后逐字节一致"],
            ["行情缓存 SHA256", recheck["行情缓存SHA256"]],
            ["GitHub Actions", "成功"],
            ["证据截图", "测试、回测、逻辑修复和 Actions 页面"],
        ],
        widths=[5.0, 11.0],
    )
    _paragraph(
        doc,
        "项目由组长统筹需求拆解、开发优先级、结果验收和最终提交，初始数据清洗与 Git 仓库初始化由小组协作完成。数据口径、策略逻辑、回测结果、研究台和报告由全体成员共同复核。答辩以团队共同成果和协作过程为主线，不展开个人交付清单。",
    )
    doc.add_heading("第十章 AI 辅助与人工校验", level=1)
    _table(
        doc,
        ["环节", "AI 使用", "人工校验"],
        [
            ["数据抓取", "生成初版脚本", "检查字段、复权、停复牌和单位"],
            ["回测引擎", "生成骨架", "逐项核对撮合、费用、整手和时序"],
            ["因子检验", "协助实现 IC 和正交化", "检查未来收益只用于检验"],
            ["实验与报告", "生成表格和文字草稿", "重新运行并与 metrics 文件核对"],
            ["HTML 和图表", "生成版式代码", "检查中文、数字和截断"],
        ],
        widths=[3.3, 6.0, 7.2],
    )
    _paragraph(
        doc,
        "AI 输出没有被直接视为正确结果。因子逻辑、回测口径、指标公式、样本外选择和结果解释均经过人工检查。实验过程中发现的零权重因子依赖问题、CRLF 哈希差异和样本外失效均保留在决策记录中。",
    )

    doc.add_heading("第十一章 结论", level=1)
    _paragraph(
        doc,
        "本项目完成了数据、因子、策略、回测、指标、图表、实验和证据闭环。正式稳健版在 2018 至 2026 年的回测中降低最大回撤，但没有形成统计显著的稳定 Alpha，样本外超额接近零。",
    )
    _paragraph(
        doc,
        "增强实验说明，正交化和连续方向仓位可以提高样本内表现，却可能在样本外失效。最终保留简单版本不是缺少创新，而是使用样本外证据拒绝过拟合。后续若补充历史行业分类、Point-in-Time 财务数据、全收益基准和盘口数据，可以进一步检验价值、成长、质量和容量模型。",
    )

    doc.add_heading("附录 A 关键代码结构", level=1)
    _code(
        doc,
        """
qtrade/
├─ data/loader.py
├─ factors/library.py
├─ strategy/multifactor.py
├─ engine/backtest.py
├─ engine/broker.py
├─ analytics/metrics.py
├─ analytics/factor_test.py
└─ analytics/report.py

scripts/
├─ download_data.py
├─ factor_report.py
├─ analysis_v2.py
├─ evaluate_final_robust.py
└─ verify_artifacts.py
        """,
    )

    appendix_b = doc.add_heading("附录 B 结果文件", level=1)
    appendix_b.paragraph_format.page_break_before = True
    _table(
        doc,
        ["文件", "内容"],
        [
            ["output/nav.csv", "每日策略、基准、回撤和仓位"],
            ["output/trades.csv", "逐笔成交、费用和已实现盈亏"],
            ["output/metrics.json", "全样本、样本内、样本外、年度和交易指标"],
            ["output/report.md", "自动生成的基准结果报告"],
            ["output/analysis_v2/", "因子诊断、11 组实验、压力测试和归因"],
            ["data/manifests/", "数据快照、复现记录和 SHA256"],
        ],
        widths=[5.8, 10.2],
    )

    _keep_only_cover_page_break(doc)
    doc.save(OUTPUT)
    return OUTPUT


if __name__ == "__main__":
    path = build()
    print(path)
