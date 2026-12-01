(() => {
  "use strict";

  const DATA = window.QTRADE_DATA;
  if (!DATA) {
    document.body.innerHTML =
      '<main style="padding:40px;font-family:sans-serif"><h1>数据文件未加载</h1><p>请通过 server.py 启动，或确认 assets/site-data.js 存在。</p></main>';
    return;
  }

  const NAV = DATA.nav.map((row) => ({
    date: row[0],
    strategy: row[1],
    benchmark: row[2],
    strategyDd: row[3],
    benchmarkDd: row[4],
    exposure: row[5],
  }));
  const TRADES = DATA.trades;
  const REBALANCES = DATA.rebalances;
  const TRADING_DAYS = 252;
  const BASE_CASH_RATE = 0.02;
  const BASE_FEE = {
    commission: 0.00025,
    transfer: 0.00001,
    stamp: 0.0005,
    minCommission: 5,
    slippage: 0.001,
  };

  const COLORS = {
    ink: "#14211f",
    muted: "#697874",
    line: "#dce4e1",
    grid: "#e8eeec",
    teal: "#0e7c70",
    tealBright: "#3fc5ae",
    blue: "#3f7198",
    amber: "#ba8425",
    purple: "#7664aa",
    red: "#bd554e",
    surface: "#ffffff",
  };

  const VIEW_META = {
    overview: { kicker: "投研总览", title: "多因子策略研究台" },
    strategy: { kicker: "策略逻辑", title: "策略设计逻辑" },
    lab: { kicker: "回测实验", title: "回测实验台" },
    experiments: { kicker: "对照实验", title: "对照实验" },
    robustness: { kicker: "稳健性", title: "稳健性与失效边界" },
    system: { kicker: "系统架构", title: "系统架构" },
    evidence: { kicker: "数据与证据", title: "数据与证据" },
  };

  const FACTOR_LABELS = {
    low_turnover: "低换手",
    low_vol: "低波动",
    reversal_20: "20 日反转",
    reversal_5: "5 日反转",
    value: "价值 EP",
    bp: "账面市值比",
    mom_short: "短期动量",
    momentum_120: "120 日动量",
    mom_long: "60 日动量",
    vol_60: "60 日波动",
  };

  const state = {
    view: "overview",
    overviewRange: "full",
    labPreset: "full",
    labTable: "metrics",
    labResult: null,
    experimentFilter: "all",
    selectedExperiment: "A",
  };

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

  const escapeHTML = (value) =>
    String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#039;");

  const clamp = (value, min, max) => Math.min(max, Math.max(min, value));
  const mean = (values) => values.reduce((sum, value) => sum + value, 0) / Math.max(values.length, 1);
  const std = (values) => {
    if (values.length < 2) return 0;
    const avg = mean(values);
    return Math.sqrt(values.reduce((sum, value) => sum + (value - avg) ** 2, 0) / (values.length - 1));
  };
  const pct = (value, digits = 2) =>
    Number.isFinite(value) ? `${value >= 0 ? "+" : ""}${(value * 100).toFixed(digits)}%` : "—";
  const pctAbs = (value, digits = 2) =>
    Number.isFinite(value) ? `${(value * 100).toFixed(digits)}%` : "—";
  const number = (value, digits = 2) => (Number.isFinite(value) ? value.toFixed(digits) : "—");
  const money = (value) =>
    Number.isFinite(value)
      ? `¥${new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 0 }).format(value)}`
      : "—";
  const dateParse = (date) => new Date(`${date}T00:00:00`);
  const dateBetween = (date, start, end) => date >= start && date <= end;
  const unique = (values) => Array.from(new Set(values));
  const debounce = (fn, wait = 100) => {
    let timer;
    return (...args) => {
      clearTimeout(timer);
      timer = setTimeout(() => fn(...args), wait);
    };
  };

  let toastTimer;
  function toast(message) {
    const element = $("#toast");
    element.textContent = message;
    element.classList.add("is-visible");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => element.classList.remove("is-visible"), 2600);
  }

  function showTooltip(html, clientX, clientY) {
    const tooltip = $("#chart-tooltip");
    tooltip.innerHTML = html;
    tooltip.hidden = false;
    const offset = 14;
    const width = tooltip.offsetWidth;
    const height = tooltip.offsetHeight;
    const left = clamp(clientX + offset, 8, window.innerWidth - width - 8);
    const top = clamp(clientY + offset, 8, window.innerHeight - height - 8);
    tooltip.style.left = `${left}px`;
    tooltip.style.top = `${top}px`;
  }

  function hideTooltip() {
    $("#chart-tooltip").hidden = true;
  }

  function setupNavigation() {
    const sidebar = $("#sidebar");
    const menuToggle = $("#menu-toggle");
    const closeMenu = () => {
      sidebar.classList.remove("is-open");
      menuToggle.setAttribute("aria-expanded", "false");
      menuToggle.innerHTML = '<svg class="icon"><use href="#i-menu"></use></svg>';
    };

    menuToggle.addEventListener("click", () => {
      const open = !sidebar.classList.contains("is-open");
      sidebar.classList.toggle("is-open", open);
      menuToggle.setAttribute("aria-expanded", String(open));
      menuToggle.innerHTML = `<svg class="icon"><use href="#i-${open ? "close" : "menu"}"></use></svg>`;
    });

    $$(".nav-link").forEach((link) => {
      link.addEventListener("click", () => {
        if (window.innerWidth <= 840) closeMenu();
      });
    });

    window.addEventListener("hashchange", () => setView(location.hash.slice(1) || "overview"));
    setView(location.hash.slice(1) || "overview", false);
  }

  function setView(view, scroll = true) {
    if (!VIEW_META[view]) view = "overview";
    state.view = view;
    $$(".view").forEach((panel) => {
      panel.hidden = panel.dataset.viewPanel !== view;
    });
    $$(".nav-link").forEach((link) => {
      const active = link.dataset.view === view;
      link.classList.toggle("is-active", active);
      if (active) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    });
    $("#page-kicker").textContent = VIEW_META[view].kicker;
    document.title = `${VIEW_META[view].title} | QTrade Research Lab`;
    if (scroll) window.scrollTo({ top: 0, behavior: "smooth" });
    requestAnimationFrame(() => renderViewCharts(view));
  }

  function renderViewCharts(view) {
    if (view === "overview") renderOverview();
    if (view === "strategy") renderStrategy();
    if (view === "lab") renderLab();
    if (view === "experiments") renderExperiments();
    if (view === "robustness") renderRobustness();
    if (view === "evidence") renderEvidence();
  }

  function sliceNav(start, end) {
    return NAV.filter((row) => dateBetween(row.date, start, end));
  }

  function normalizeSeries(rows, key) {
    if (!rows.length) return [];
    const base = rows[0][key] || 1;
    return rows.map((row) => row[key] / base);
  }

  function drawdownSeries(values) {
    let peak = -Infinity;
    return values.map((value) => {
      peak = Math.max(peak, value);
      return value / peak - 1;
    });
  }

  function computeMetrics(rows, { riskFreeRate = 0.02 } = {}) {
    if (!rows.length) return null;
    const strategy = rows.map((row) => row.strategy);
    const benchmark = rows.map((row) => row.benchmark);
    const dates = rows.map((row) => row.date);
    const strategyReturns = strategy.slice(1).map((value, index) => value / strategy[index] - 1);
    const benchmarkReturns = benchmark.slice(1).map((value, index) => value / benchmark[index] - 1);
    const strategyDd = drawdownSeries(strategy);
    const benchmarkDd = drawdownSeries(benchmark);
    const n = strategy.length;
    const totalReturn = strategy[n - 1] / strategy[0] - 1;
    const benchmarkTotal = benchmark[n - 1] / benchmark[0] - 1;
    const cagr = Math.pow(strategy[n - 1] / strategy[0], TRADING_DAYS / Math.max(1, n - 1)) - 1;
    const benchmarkCagr =
      Math.pow(benchmark[n - 1] / benchmark[0], TRADING_DAYS / Math.max(1, n - 1)) - 1;
    const annualVol = std(strategyReturns) * Math.sqrt(TRADING_DAYS);
    const benchmarkVol = std(benchmarkReturns) * Math.sqrt(TRADING_DAYS);
    const excessReturns = strategyReturns.map(
      (value, index) => value - benchmarkReturns[index],
    );
    const sharpe =
      std(strategyReturns) > 0
        ? ((mean(strategyReturns) - riskFreeRate / TRADING_DAYS) / std(strategyReturns)) *
          Math.sqrt(TRADING_DAYS)
        : NaN;
    const benchmarkSharpe =
      std(benchmarkReturns) > 0
        ? ((mean(benchmarkReturns) - riskFreeRate / TRADING_DAYS) / std(benchmarkReturns)) *
          Math.sqrt(TRADING_DAYS)
        : NaN;
    const informationRatio =
      std(excessReturns) > 0
        ? (mean(excessReturns) / std(excessReturns)) * Math.sqrt(TRADING_DAYS)
        : NaN;
    let mdIndex = 0;
    strategyDd.forEach((value, index) => {
      if (value < strategyDd[mdIndex]) mdIndex = index;
    });
    let troughIndex = 0;
    benchmarkDd.forEach((value, index) => {
      if (value < benchmarkDd[troughIndex]) troughIndex = index;
    });
    const maxDrawdown = strategyDd[mdIndex] ?? 0;
    const benchmarkDrawdown = benchmarkDd[troughIndex] ?? 0;
    let peakIndex = 0;
    for (let i = 0; i <= mdIndex; i += 1) {
      if (strategy[i] >= strategy[peakIndex]) peakIndex = i;
    }
    return {
      totalReturn,
      benchmarkTotal,
      excessTotal: totalReturn - benchmarkTotal,
      cagr,
      benchmarkCagr,
      excessCagr: cagr - benchmarkCagr,
      annualVol,
      benchmarkVol,
      maxDrawdown,
      benchmarkDrawdown,
      sharpe,
      benchmarkSharpe,
      informationRatio,
      calmar: maxDrawdown < 0 ? cagr / Math.abs(maxDrawdown) : NaN,
      drawdownPeakDate: dates[peakIndex],
      drawdownTroughDate: dates[mdIndex],
      days: n,
      start: dates[0],
      end: dates[n - 1],
      strategy,
      benchmark,
      strategyDd,
      benchmarkDd,
      dates,
      yearly: yearlyReturns(rows),
    };
  }

  function yearlyReturns(rows) {
    const years = unique(rows.map((row) => row.date.slice(0, 4)));
    return years.map((year) => {
      const subset = rows.filter((row) => row.date.startsWith(year));
      const first = subset[0];
      const last = subset[subset.length - 1];
      const strategy = last.strategy / first.strategy - 1;
      const benchmark = last.benchmark / first.benchmark - 1;
      return { year, strategy, benchmark, excess: strategy - benchmark };
    });
  }

  function lineChart(container, options) {
    if (!container) return;
    const {
      rows,
      series,
      boundary,
      formatY = (value) => number(value, 2),
      yTickCount = 5,
      height = 360,
      ariaLabel = "趋势图",
      areaSeries = null,
    } = options;
    if (!rows.length || !series.length) {
      container.innerHTML = '<div class="empty-chart">当前区间没有可绘制的数据</div>';
      return;
    }
    const width = 1000;
    const margin = { top: 20, right: 24, bottom: 36, left: 60 };
    const plotW = width - margin.left - margin.right;
    const plotH = height - margin.top - margin.bottom;
    const values = series.flatMap((item) => rows.map((row) => row[item.key])).filter(Number.isFinite);
    let min = Math.min(...values);
    let max = Math.max(...values);
    if (!Number.isFinite(min) || !Number.isFinite(max)) {
      container.innerHTML = '<div class="empty-chart">当前区间没有可绘制的数据</div>';
      return;
    }
    if (min === max) {
      min -= 0.01;
      max += 0.01;
    }
    const pad = (max - min) * 0.09;
    min -= pad;
    max += pad;
    const x = (index) => margin.left + (index / Math.max(1, rows.length - 1)) * plotW;
    const y = (value) => margin.top + ((max - value) / (max - min)) * plotH;
    const pathFor = (key) =>
      rows
        .map((row, index) => `${index === 0 ? "M" : "L"}${x(index).toFixed(2)},${y(row[key]).toFixed(2)}`)
        .join(" ");
    const areaPath = areaSeries
      ? `${pathFor(areaSeries)} L${x(rows.length - 1)},${margin.top + plotH} L${x(0)},${
          margin.top + plotH
        } Z`
      : "";

    const xTickIndexes = unique(
      Array.from({ length: 6 }, (_, index) =>
        Math.round((index / 5) * (rows.length - 1)),
      ),
    );
    const yTicks = Array.from({ length: yTickCount }, (_, index) => {
      const ratio = index / (yTickCount - 1);
      return max - ratio * (max - min);
    });
    let boundaryX = null;
    if (boundary) {
      const index = rows.findIndex((row) => row.date >= boundary);
      if (index > 0 && index < rows.length) boundaryX = x(index);
    }
    const grid = yTicks
      .map((tick) => {
        const yy = y(tick);
        return `<line x1="${margin.left}" y1="${yy}" x2="${width - margin.right}" y2="${yy}" class="chart-grid-line"/><text x="${
          margin.left - 10
        }" y="${yy + 3}" text-anchor="end" class="chart-axis-text">${escapeHTML(formatY(tick))}</text>`;
      })
      .join("");
    const xLabels = xTickIndexes
      .map(
        (index) =>
          `<text x="${x(index)}" y="${height - 10}" text-anchor="middle" class="chart-axis-text">${rows[
            index
          ].date.slice(0, 7)}</text>`,
      )
      .join("");
    const seriesPaths = series
      .map(
        (item) =>
          `<path d="${pathFor(item.key)}" fill="none" stroke="${item.color}" stroke-width="${
            item.width || 2
          }" stroke-linecap="round" stroke-linejoin="round" class="chart-line" data-series="${item.key}"/>`,
      )
      .join("");
    const hoverDots = series
      .map(
        (item) =>
          `<circle r="4" fill="${item.color}" stroke="#ffffff" stroke-width="2" class="hover-dot" data-hover="${item.key}" opacity="0"/>`,
      )
      .join("");

    container.innerHTML = `
      <svg viewBox="0 0 ${width} ${height}" role="img" aria-label="${escapeHTML(ariaLabel)}">
        <defs>
          <clipPath id="plot-${container.id}">
            <rect x="${margin.left}" y="${margin.top}" width="${plotW}" height="${plotH}"></rect>
          </clipPath>
        </defs>
        ${
          boundaryX == null
            ? ""
            : `<rect x="${boundaryX}" y="${margin.top}" width="${
                width - margin.right - boundaryX
              }" height="${plotH}" class="sample-band"/><line x1="${boundaryX}" y1="${margin.top}" x2="${boundaryX}" y2="${
                margin.top + plotH
              }" class="sample-boundary"/>`
        }
        ${grid}
        ${xLabels}
        ${areaPath ? `<path d="${areaPath}" fill="${COLORS.teal}" opacity="0.10" clip-path="url(#plot-${container.id})"/>` : ""}
        <g clip-path="url(#plot-${container.id})">${seriesPaths}</g>
        ${hoverDots}
        <line x1="${margin.left}" y1="${margin.top}" x2="${margin.left}" y2="${
          margin.top + plotH
        }" class="chart-axis"/>
        <line x1="${margin.left}" y1="${margin.top + plotH}" x2="${
          width - margin.right
        }" y2="${margin.top + plotH}" class="chart-axis"/>
        <line y1="${margin.top}" y2="${margin.top + plotH}" class="hover-line" opacity="0"/>
        <rect class="chart-hit" x="${margin.left}" y="${margin.top}" width="${plotW}" height="${plotH}" fill="transparent"/>
      </svg>`;

    const svg = container.querySelector("svg");
    const hit = svg.querySelector(".chart-hit");
    const hoverLine = svg.querySelector(".hover-line");
    const dots = Array.from(svg.querySelectorAll(".hover-dot"));
    const move = (event) => {
      const rect = svg.getBoundingClientRect();
      const localX = ((event.clientX - rect.left) / rect.width) * width;
      const ratio = clamp((localX - margin.left) / plotW, 0, 1);
      const index = Math.round(ratio * (rows.length - 1));
      const row = rows[index];
      const xx = x(index);
      hoverLine.setAttribute("x1", xx);
      hoverLine.setAttribute("x2", xx);
      hoverLine.setAttribute("opacity", "1");
      dots.forEach((dot) => {
        const item = series.find((entry) => entry.key === dot.dataset.hover);
        dot.setAttribute("cx", xx);
        dot.setAttribute("cy", y(row[item.key]));
        dot.setAttribute("opacity", "1");
      });
      const tooltipRows = series
        .map(
          (item) =>
            `<span><i class="tooltip-key" style="background:${item.color}"></i>${escapeHTML(
              item.label,
            )} ${escapeHTML(formatY(row[item.key]))}</span>`,
        )
        .join("");
      showTooltip(`<strong>${escapeHTML(row.date)}</strong>${tooltipRows}`, event.clientX, event.clientY);
    };
    hit.addEventListener("pointermove", move);
    hit.addEventListener("pointerleave", () => {
      hideTooltip();
      hoverLine.setAttribute("opacity", "0");
      dots.forEach((dot) => dot.setAttribute("opacity", "0"));
    });
  }

  function barChart(container, options) {
    if (!container) return;
    const {
      categories,
      series,
      formatY = (value) => pct(value),
      height = 290,
      ariaLabel = "柱状图",
    } = options;
    if (!categories.length) return;
    const width = 1000;
    const margin = { top: 20, right: 22, bottom: 42, left: 54 };
    const plotW = width - margin.left - margin.right;
    const plotH = height - margin.top - margin.bottom;
    const values = series.flatMap((item) => item.values);
    const min = Math.min(0, ...values);
    const max = Math.max(0, ...values);
    const pad = (max - min) * 0.1 || 0.01;
    const domainMin = min - pad;
    const domainMax = max + pad;
    const x = (index) => margin.left + (index / categories.length) * plotW;
    const band = plotW / categories.length;
    const barW = Math.min(22, (band * 0.62) / Math.max(1, series.length));
    const y = (value) =>
      margin.top + ((domainMax - value) / (domainMax - domainMin)) * plotH;
    const ticks = Array.from({ length: 5 }, (_, index) => {
      const ratio = index / 4;
      return domainMax - ratio * (domainMax - domainMin);
    });
    const grid = ticks
      .map(
        (tick) =>
          `<line x1="${margin.left}" y1="${y(tick)}" x2="${
            width - margin.right
          }" y2="${y(tick)}" class="chart-grid-line"/><text x="${margin.left - 9}" y="${
            y(tick) + 3
          }" text-anchor="end" class="chart-axis-text">${escapeHTML(formatY(tick))}</text>`,
      )
      .join("");
    const bars = categories
      .map((category, categoryIndex) => {
        const zero = y(0);
        return series
          .map((item, seriesIndex) => {
            const value = item.values[categoryIndex] ?? 0;
            const yy = y(value);
            const top = Math.min(yy, zero);
            const h = Math.max(1, Math.abs(zero - yy));
            const bx = x(categoryIndex) + band / 2 - (barW * series.length) / 2 + seriesIndex * barW;
            return `<rect x="${bx}" y="${top}" width="${barW - 2}" height="${h}" rx="1.5" fill="${
              item.color
            }" class="chart-bar" data-label="${escapeHTML(category)}" data-value="${escapeHTML(
              formatY(value),
            )}" data-series="${escapeHTML(item.label)}"/>`;
          })
          .join("");
      })
      .join("");
    const labels = categories
      .map(
        (category, index) =>
          `<text x="${x(index) + band / 2}" y="${
            height - 13
          }" text-anchor="middle" class="chart-axis-text">${escapeHTML(category)}</text>`,
      )
      .join("");
    container.innerHTML = `
      <svg viewBox="0 0 ${width} ${height}" role="img" aria-label="${escapeHTML(ariaLabel)}">
        ${grid}
        ${bars}
        ${labels}
        <line x1="${margin.left}" y1="${y(0)}" x2="${width - margin.right}" y2="${y(
          0,
        )}" class="chart-axis"/>
      </svg>`;
    $$(".chart-bar", container).forEach((bar) => {
      bar.addEventListener("pointermove", (event) => {
        showTooltip(
          `<strong>${bar.dataset.label}</strong><span>${bar.dataset.series} ${bar.dataset.value}</span>`,
          event.clientX,
          event.clientY,
        );
      });
      bar.addEventListener("pointerleave", hideTooltip);
    });
  }

  function horizontalBars(container, items) {
    if (!container) return;
    const width = 1000;
    const rowHeight = 34;
    const margin = { top: 18, right: 66, bottom: 24, left: 112 };
    const height = margin.top + margin.bottom + items.length * rowHeight;
    const plotW = width - margin.left - margin.right;
    const maxAbs = Math.max(0.15, ...items.map((item) => Math.abs(item.value)));
    const xMin = -maxAbs;
    const xMax = maxAbs;
    const x = (value) => margin.left + ((value - xMin) / (xMax - xMin)) * plotW;
    const zeroX = x(0);
    const rows = items
      .map((item, index) => {
        const yy = margin.top + index * rowHeight + 8;
        const valueX = x(item.value);
        const left = Math.min(zeroX, valueX);
        const barWidth = Math.max(1, Math.abs(valueX - zeroX));
        const color = item.value >= 0 ? COLORS.teal : COLORS.red;
        return `
          <text x="${margin.left - 12}" y="${yy + 13}" text-anchor="end" class="chart-axis-text chart-axis-text--strong">${escapeHTML(
            item.label,
          )}</text>
          <rect x="${left}" y="${yy}" width="${barWidth}" height="17" rx="2" fill="${color}" opacity="0.88"/>
          <text x="${item.value >= 0 ? valueX + 8 : valueX - 8}" y="${yy + 13}" text-anchor="${
            item.value >= 0 ? "start" : "end"
          }" class="chart-value-text">${item.value.toFixed(3)}</text>`;
      })
      .join("");
    container.innerHTML = `
      <svg viewBox="0 0 ${width} ${height}" role="img" aria-label="因子 IC 均值">
        <line x1="${zeroX}" y1="${margin.top}" x2="${zeroX}" y2="${
          height - margin.bottom
        }" class="chart-axis"/>
        ${rows}
      </svg>`;
  }

  function lineChartSmall(container, labels, series, formatY = (v) => pct(v)) {
    lineChart(container, {
      rows: labels.map((label, index) => {
        const row = { date: label };
        series.forEach((item) => {
          row[item.key] = item.values[index];
        });
        return row;
      }),
      series: series.map((item) => ({
        key: item.key,
        label: item.label,
        color: item.color,
      })),
      formatY,
      height: 280,
      ariaLabel: "分组收益",
    });
  }

  function renderOverview() {
    const metrics = DATA.metrics.full;
    $("#metric-total").textContent = pct(metrics.strategy.total_return);
    $("#metric-total-bench").textContent = pct(metrics.benchmark.total_return);
    $("#metric-cagr").textContent = pct(metrics.strategy.cagr);
    $("#metric-cagr-bench").textContent = pct(metrics.benchmark.cagr);
    $("#metric-mdd").textContent = pct(metrics.strategy.max_drawdown);
    $("#metric-mdd-bench").textContent = pct(metrics.benchmark.max_drawdown);
    $("#metric-sharpe").textContent = number(metrics.strategy.sharpe);
    $("#metric-sharpe-bench").textContent = number(metrics.benchmark.sharpe);
    $("#metric-total-bar").style.width = `${clamp(
      (metrics.strategy.total_return / 0.6) * 100,
      4,
      100,
    )}%`;
    $("#metric-cagr-bar").style.width = `${clamp(
      (metrics.strategy.cagr / 0.08) * 100,
      4,
      100,
    )}%`;
    $("#metric-mdd-bar").style.width = `${clamp(
      (Math.abs(metrics.strategy.max_drawdown) / Math.abs(metrics.benchmark.max_drawdown)) * 100,
      8,
      100,
    )}%`;
    $("#metric-sharpe-bar").style.width = `${clamp(metrics.strategy.sharpe * 250, 4, 100)}%`;

    const ranges = {
      full: ["2018-01-02", "2026-11-27", "策略与基准均从 1.0 起算"],
      in: ["2018-01-02", "2022-12-30", "参数确定区间：2018-01-02 — 2022-12-30"],
      out: ["2023-01-03", "2026-11-27", "冻结参数后样本外：2023-01-03 — 2026-11-27"],
    };
    const [start, end, note] = ranges[state.overviewRange];
    const baseRows = sliceNav(start, end);
    const strategyBase = baseRows[0]?.strategy || 1;
    const benchmarkBase = baseRows[0]?.benchmark || 1;
    const rows = baseRows.map((row) => ({
      ...row,
      strategy: row.strategy / strategyBase,
      benchmark: row.benchmark / benchmarkBase,
    }));
    lineChart($("#overview-chart"), {
      rows,
      series: [
        { key: "strategy", label: "策略", color: COLORS.teal, width: 2.4 },
        { key: "benchmark", label: "沪深 300", color: COLORS.blue, width: 1.7 },
      ],
      boundary: state.overviewRange === "full" ? "2023-01-03" : null,
      formatY: (value) => value.toFixed(2),
      height: 370,
      ariaLabel: "策略与沪深 300 归一化净值曲线",
    });
    $("#overview-range-note").textContent = note;
    barChart($("#overview-yearly-chart"), {
      categories: DATA.metrics.yearly.map((row) => String(row.year)),
      series: [
        {
          label: "策略",
          color: COLORS.teal,
          values: DATA.metrics.yearly.map((row) => row.strategy),
        },
        {
          label: "沪深 300",
          color: COLORS.blue,
          values: DATA.metrics.yearly.map((row) => row.benchmark),
        },
      ],
      formatY: (value) => pct(value, 0),
      height: 290,
      ariaLabel: "分年度策略与基准收益",
    });
    const bucketCount = 210;
    const timeline = $("#overview-exposure");
    timeline.innerHTML = "";
    for (let i = 0; i < bucketCount; i += 1) {
      const startIndex = Math.floor((i / bucketCount) * NAV.length);
      const endIndex = Math.max(startIndex + 1, Math.floor(((i + 1) / bucketCount) * NAV.length));
      const subset = NAV.slice(startIndex, endIndex);
      const exposure = mean(subset.map((row) => row.exposure));
      const segment = document.createElement("span");
      segment.className = `exposure-segment${exposure >= 0.5 ? " is-on" : ""}`;
      segment.style.height = `${Math.max(8, exposure * 66)}px`;
      segment.title = `${subset[0]?.date || ""} — 平均仓位 ${pctAbs(exposure, 0)}`;
      timeline.appendChild(segment);
    }
  }

  function renderStrategy() {
    horizontalBars(
      $("#factor-ic-chart"),
      DATA.factorIc.map((item) => ({
        label: FACTOR_LABELS[item.factor] || item.factor,
        value: item.icMean,
      })),
    );
    $("#factor-table").innerHTML = DATA.factorIc
      .map((item) => {
        const selected = item.factor === "low_turnover" || item.factor === "low_vol";
        const rejected =
          item.factor === "reversal_20" ||
          item.factor === "reversal_5" ||
          item.factor === "mom_long" ||
          item.factor === "vol_60" ||
          item.factor === "value";
        return `<tr>
          <td>${escapeHTML(FACTOR_LABELS[item.factor] || item.factor)}</td>
          <td class="num ${item.icMean >= 0 ? "table-positive" : "table-negative"}">${number(
            item.icMean,
            3,
          )}</td>
          <td class="num">${number(item.icIr, 2)}</td>
          <td class="num">${number(item.tStat, 2)}</td>
          <td><span class="table-badge ${selected ? "is-selected" : ""}">${
            selected ? "采用" : rejected ? "未采用" : "观察"
          }</span></td>
        </tr>`;
      })
      .join("");
    const groups = ["Q1", "Q2", "Q3", "Q4", "Q5"];
    const factorSeries = ["low_turnover", "low_vol"].map((factor, index) => ({
      key: factor,
      label: FACTOR_LABELS[factor],
      color: index === 0 ? COLORS.teal : COLORS.blue,
      values: groups.map(
        (group) =>
          DATA.quantiles.find((row) => row.factor === factor && row.group === group)
            ?.meanReturn ?? 0,
      ),
    }));
    lineChartSmall($("#quantile-chart"), groups, factorSeries);
  }

  function scenarioCostDelta(trade, config) {
    if (
      Math.abs(config.initialCapital - 1_000_000) < 1e-8 &&
      Math.abs(config.slippageBps - 10) < 1e-8 &&
      Math.abs(config.commissionBps - 2.5) < 1e-8
    ) {
      return 0;
    }
    const capitalScale = config.initialCapital / 1_000_000;
    const amount = (trade.amount || 0) * capitalScale;
    const commission = Math.max(
      BASE_FEE.minCommission,
      amount * (config.commissionBps / 10000),
    );
    const transfer = amount * BASE_FEE.transfer;
    const stamp = trade.side === "sell" ? amount * BASE_FEE.stamp : 0;
    const slippageDelta = amount * ((config.slippageBps - 10) / 10000);
    const scenarioFee = commission + transfer + stamp + slippageDelta;
    const baselineScaled = (trade.fee || 0) * capitalScale;
    return scenarioFee - baselineScaled;
  }

  function runLocalScenario(config) {
    const baseRows = sliceNav(config.startDate, config.endDate);
    if (baseRows.length < 60) throw new Error("所选区间少于 60 个交易日，无法形成有效的风险指标。");
    const start = baseRows[0].date;
    const end = baseRows[baseRows.length - 1].date;
    const costByDate = new Map();
    TRADES.filter((trade) => dateBetween(trade.date, start, end)).forEach((trade) => {
      const delta = scenarioCostDelta(trade, config);
      costByDate.set(trade.date, (costByDate.get(trade.date) || 0) + delta);
    });
    const exposureScale = config.exposureScale;
    const cashDaily = (config.cashRate / 100) / TRADING_DAYS;
    const useBaselinePath =
      Math.abs(exposureScale - 1) < 1e-10 && Math.abs(config.cashRate - 2) < 1e-10;
    let nav = 1;
    let previousExposure = baseRows[0].exposure || 0;
    const resultRows = [];
    let cumulativeExtraCost = 0;
    baseRows.forEach((row, index) => {
      let effectiveExposure = row.exposure;
      if (index === 0) {
        nav = 1;
      } else {
        const baseReturn = baseRows[index].strategy / baseRows[index - 1].strategy - 1;
        let scenarioReturn = baseReturn;
        if (!useBaselinePath) {
          const baseCash = (BASE_CASH_RATE / TRADING_DAYS) * (1 - previousExposure);
          const riskyReturn =
            previousExposure > 1e-8 ? (baseReturn - baseCash) / previousExposure : 0;
          effectiveExposure = clamp(previousExposure * exposureScale, 0, 1);
          scenarioReturn =
            riskyReturn * effectiveExposure + cashDaily * (1 - effectiveExposure);
        }
        nav *= 1 + scenarioReturn;
      }
      const extraCost = costByDate.get(row.date) || 0;
      if (extraCost !== 0) {
        cumulativeExtraCost += extraCost;
        nav *= Math.max(0.01, 1 - extraCost / Math.max(1, config.initialCapital * nav));
      }
      resultRows.push({
        date: row.date,
        strategy: nav,
        benchmark: row.benchmark,
        exposure: useBaselinePath ? row.exposure : effectiveExposure,
        benchmarkDd: 0,
        strategyDd: 0,
      });
      previousExposure = row.exposure;
    });
    const benchmarkBase = baseRows[0].benchmark;
    resultRows.forEach((row) => {
      row.benchmark /= benchmarkBase;
    });
    const strategyDd = drawdownSeries(resultRows.map((row) => row.strategy));
    const benchmarkDd = drawdownSeries(resultRows.map((row) => row.benchmark));
    resultRows.forEach((row, index) => {
      row.strategyDd = strategyDd[index];
      row.benchmarkDd = benchmarkDd[index];
    });
    const metrics = computeMetrics(resultRows, { riskFreeRate: config.cashRate / 100 });
    const selectedTrades = TRADES.filter((trade) => dateBetween(trade.date, start, end));
    return {
      engine: "浏览器本地",
      config,
      rows: resultRows,
      metrics,
      trades: selectedTrades,
      extraCost: cumulativeExtraCost,
      endingCapital: config.initialCapital * resultRows[resultRows.length - 1].strategy,
    };
  }

  async function runScenario(config) {
    if (location.protocol === "http:" || location.protocol === "https:") {
      try {
        const response = await fetch("/api/run", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(config),
        });
        if (!response.ok) {
          const payload = await response.json().catch(() => ({}));
          throw new Error(payload.error || `计算服务返回 ${response.status}`);
        }
        const result = await response.json();
        return { ...result, engine: "Python 本地内核" };
      } catch (error) {
        const fallback = runLocalScenario(config);
        fallback.engine = "浏览器本地备用";
        return fallback;
      }
    }
    return runLocalScenario(config);
  }

  function labConfigFromForm() {
    return {
      startDate: $("#lab-start").value,
      endDate: $("#lab-end").value,
      initialCapital: Number($("#lab-capital").value),
      slippageBps: Number($("#lab-slippage").value),
      commissionBps: Number($("#lab-commission").value),
      cashRate: Number($("#lab-riskfree").value),
      exposureScale: Number($("#lab-exposure").value),
      showBenchmark: $("#lab-benchmark").checked,
    };
  }

  function validateLabConfig(config) {
    if (!config.startDate || !config.endDate) return "请选择完整的开始和结束日期。";
    if (config.startDate >= config.endDate) return "开始日期必须早于结束日期。";
    if (config.startDate < "2018-01-02" || config.endDate > "2026-11-27") {
      return "回测日期必须位于 2018-01-02 至 2026-11-27。";
    }
    if (!Number.isFinite(config.initialCapital) || config.initialCapital < 10000) {
      return "初始资金不得低于 10,000 元。";
    }
    if (config.slippageBps < 0 || config.slippageBps > 100) return "单边滑点必须位于 0—100bp。";
    if (config.commissionBps < 0 || config.commissionBps > 50) return "佣金必须位于 0—50bp。";
    if (config.cashRate < -5 || config.cashRate > 20) return "现金收益率必须位于 -5%—20%。";
    if (config.exposureScale < 0.5 || config.exposureScale > 1.5) {
      return "仓位缩放必须位于 0.50—1.50 倍。";
    }
    return "";
  }

  function setupLab() {
    $("#lab-exposure").addEventListener("input", () => {
      $("#exposure-output").textContent = `${Number($("#lab-exposure").value).toFixed(2)}×`;
    });
    $$("[data-lab-preset]").forEach((button) => {
      button.addEventListener("click", () => {
        state.labPreset = button.dataset.labPreset;
        $$("[data-lab-preset]").forEach((item) =>
          item.classList.toggle("is-active", item === button),
        );
        const ranges = {
          full: ["2018-01-02", "2026-11-27"],
          in: ["2018-01-02", "2022-12-30"],
          out: ["2023-01-03", "2026-11-27"],
        };
        [$("#lab-start").value, $("#lab-end").value] = ranges[state.labPreset];
      });
    });
    $("#lab-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const config = labConfigFromForm();
      const error = validateLabConfig(config);
      $("#lab-error").textContent = error;
      if (error) return;
      const button = $("#run-lab");
      const original = button.innerHTML;
      button.disabled = true;
      button.innerHTML = '<svg class="icon"><use href="#i-activity"></use></svg><span>计算中</span>';
      try {
        state.labResult = await runScenario(config);
        renderLab();
        $("#lab-engine-label").textContent = state.labResult.engine;
        $("#engine-mode").textContent = state.labResult.engine;
        toast("情景计算完成，指标与交易明细已更新");
      } catch (caught) {
        $("#lab-error").textContent = caught.message || "情景计算失败，请检查参数。";
      } finally {
        button.disabled = false;
        button.innerHTML = original;
      }
    });
    $("#reset-lab").addEventListener("click", () => {
      $("#lab-form").reset();
      state.labPreset = "full";
      $$("[data-lab-preset]").forEach((button) =>
        button.classList.toggle("is-active", button.dataset.labPreset === "full"),
      );
      $("#exposure-output").textContent = "1.00×";
      $("#lab-error").textContent = "";
      state.labResult = runLocalScenario(labConfigFromForm());
      renderLab();
    });
    $$("[data-lab-table]").forEach((button) => {
      button.addEventListener("click", () => {
        state.labTable = button.dataset.labTable;
        $$("[data-lab-table]").forEach((item) =>
          item.classList.toggle("is-active", item === button),
        );
        renderLabTable();
      });
    });
    const defaults = {
      startDate: "2018-01-02",
      endDate: "2026-11-27",
      initialCapital: 1_000_000,
      slippageBps: 10,
      commissionBps: 2.5,
      cashRate: 2,
      exposureScale: 1,
      showBenchmark: true,
    };
    state.labResult = runLocalScenario(defaults);
  }

  function metricCell(label, value, secondary, deltaClass = "") {
    return `<article class="metric-cell">
      <div class="metric-label">${escapeHTML(label)}</div>
      <div class="metric-value">${escapeHTML(value)}</div>
      <div class="metric-sub"><span>${escapeHTML(secondary)}</span><strong class="metric-delta ${deltaClass}"></strong></div>
    </article>`;
  }

  function renderLab() {
    if (!state.labResult) return;
    const result = state.labResult;
    const metrics = result.metrics;
    $("#lab-range").textContent = `${metrics.start} — ${metrics.end}`;
    $("#lab-days").textContent = `${metrics.days} 个交易日`;
    $("#lab-source").textContent = result.engine;
    $("#lab-cost-note").textContent =
      Math.abs(result.extraCost) < 0.01
        ? "费用与基线一致"
        : `费用差额 ${money(result.extraCost)}`;
    $("#lab-ending-capital").textContent = money(result.endingCapital);
    $("#lab-scenario-label").textContent = `${pct(metrics.cagr)} 年化 · ${pct(
      metrics.maxDrawdown,
    )} 回撤`;
    $("#lab-metrics").innerHTML = [
      metricCell("累计收益", pct(metrics.totalReturn), `基准 ${pct(metrics.benchmarkTotal)}`),
      metricCell("年化收益", pct(metrics.cagr), `基准 ${pct(metrics.benchmarkCagr)}`),
      metricCell("最大回撤", pct(metrics.maxDrawdown), `基准 ${pct(metrics.benchmarkDrawdown)}`),
      metricCell("夏普比率", number(metrics.sharpe), `基准 ${number(metrics.benchmarkSharpe)}`),
      metricCell("信息比率", number(metrics.informationRatio), "相对沪深 300"),
    ].join("");
    $$("#lab-metrics .metric-value")[2].classList.add("metric-value--risk");

    const navRows = result.rows.map((row) => ({
      ...row,
      strategy: row.strategy,
      benchmark: row.benchmark,
    }));
    const series = [{ key: "strategy", label: "情景策略", color: COLORS.teal, width: 2.4 }];
    if (result.config.showBenchmark) {
      series.push({ key: "benchmark", label: "沪深 300", color: COLORS.blue, width: 1.7 });
    }
    lineChart($("#lab-nav-chart"), {
      rows: navRows,
      series,
      boundary: null,
      formatY: (value) => value.toFixed(2),
      height: 370,
      ariaLabel: "情景归一化净值",
    });
    lineChart($("#lab-drawdown-chart"), {
      rows: result.rows,
      series: [
        { key: "strategyDd", label: "策略回撤", color: COLORS.red, width: 1.8 },
        { key: "benchmarkDd", label: "基准回撤", color: COLORS.blue, width: 1.3 },
      ],
      formatY: (value) => `${(value * 100).toFixed(0)}%`,
      height: 280,
      areaSeries: "strategyDd",
      ariaLabel: "情景回撤曲线",
    });
    renderLabTable();
  }

  function renderLabTable() {
    if (!state.labResult) return;
    const result = state.labResult;
    const metrics = result.metrics;
    if (state.labTable === "metrics") {
      $("#lab-table").innerHTML = `<table class="data-table">
        <thead><tr><th>指标</th><th class="num">情景策略</th><th class="num">沪深 300</th><th class="num">差异</th></tr></thead>
        <tbody>
          ${[
            ["累计收益率", metrics.totalReturn, metrics.benchmarkTotal, "pct"],
            ["年化收益率", metrics.cagr, metrics.benchmarkCagr, "pct"],
            ["年化波动率", metrics.annualVol, metrics.benchmarkVol, "pct"],
            ["最大回撤", metrics.maxDrawdown, metrics.benchmarkDrawdown, "pct"],
            ["夏普比率", metrics.sharpe, metrics.benchmarkSharpe, "num"],
            ["Calmar", metrics.calmar, null, "num"],
            ["信息比率", metrics.informationRatio, null, "num"],
            ["年化超额", metrics.excessCagr, null, "pct"],
          ]
            .map(([label, value, benchmark, type]) => {
              const difference =
                benchmark == null ? null : type === "pct" ? value - benchmark : value - benchmark;
              const formatter = type === "pct" ? pct : number;
              return `<tr><td>${label}</td><td class="num">${formatter(value)}</td><td class="num">${
                benchmark == null ? "—" : formatter(benchmark)
              }</td><td class="num ${
                difference == null ? "" : difference >= 0 ? "table-positive" : "table-negative"
              }">${difference == null ? "—" : formatter(difference)}</td></tr>`;
            })
            .join("")}
        </tbody>
      </table>`;
      return;
    }
    if (state.labTable === "yearly") {
      $("#lab-table").innerHTML = `<table class="data-table">
        <thead><tr><th>年份</th><th class="num">策略</th><th class="num">基准</th><th class="num">超额</th></tr></thead>
        <tbody>${metrics.yearly
          .map(
            (row) =>
              `<tr><td>${row.year}</td><td class="num ${row.strategy >= 0 ? "table-positive" : "table-negative"}">${pct(
                row.strategy,
              )}</td><td class="num">${pct(row.benchmark)}</td><td class="num ${
                row.excess >= 0 ? "table-positive" : "table-negative"
              }">${pct(row.excess)}</td></tr>`,
          )
          .join("")}</tbody>
      </table>`;
      return;
    }
    const visible = result.trades.slice(-80).reverse();
    $("#lab-table").innerHTML = `<table class="data-table">
      <thead><tr><th>日期</th><th>代码</th><th>方向</th><th class="num">股数</th><th class="num">成交额</th><th class="num">费用</th><th>原因</th></tr></thead>
      <tbody>${visible
        .map(
          (trade) =>
            `<tr><td>${trade.date}</td><td>${escapeHTML(trade.code)}</td><td><span class="table-badge ${
              trade.side === "buy" ? "is-selected" : ""
            }">${trade.side === "buy" ? "买入" : "卖出"}</span></td><td class="num">${new Intl.NumberFormat(
              "zh-CN",
            ).format(trade.shares)}</td><td class="num">${money(trade.amount)}</td><td class="num">${money(
              trade.fee,
            )}</td><td>${trade.reason === "stop_loss" ? "止损" : "调仓"}</td></tr>`,
        )
        .join("")}</tbody>
    </table>
    <div class="table-footnote">共 ${result.trades.length} 笔成交，表格显示最近 ${
      visible.length
    } 笔；导出文件包含当前区间全部成交。</div>`;
  }

  function experimentCategory(experiment) {
    const name = experiment.name;
    if (name.includes("基线")) return "base";
    if (name.includes("连续")) return "timing";
    if (name.includes("反转") || name.includes("正交")) return "factor";
    if (name.includes("持仓") || name.includes("调仓")) return "portfolio";
    return "cost";
  }

  function categoryColor(category) {
    return {
      base: COLORS.teal,
      timing: COLORS.amber,
      factor: COLORS.blue,
      portfolio: COLORS.purple,
      cost: COLORS.red,
    }[category];
  }

  function scatterChart(container) {
    const rows = DATA.experiments;
    const width = 1000;
    const height = 430;
    const margin = { top: 28, right: 30, bottom: 52, left: 66 };
    const plotW = width - margin.left - margin.right;
    const plotH = height - margin.top - margin.bottom;
    const xValues = rows.map((row) => row.cagr);
    const yValues = rows.map((row) => row.maxDrawdown);
    const xPad = (Math.max(...xValues) - Math.min(...xValues)) * 0.18;
    const yPad = (Math.max(...yValues) - Math.min(...yValues)) * 0.18;
    const xMin = Math.min(...xValues) - xPad;
    const xMax = Math.max(...xValues) + xPad;
    const yMin = Math.min(...yValues) - yPad;
    const yMax = Math.max(...yValues) + yPad;
    const x = (value) => margin.left + ((value - xMin) / (xMax - xMin)) * plotW;
    const y = (value) => margin.top + ((yMax - value) / (yMax - yMin)) * plotH;
    const xTicks = Array.from({ length: 6 }, (_, index) =>
      xMin + (index / 5) * (xMax - xMin),
    );
    const yTicks = Array.from({ length: 5 }, (_, index) =>
      yMin + (index / 4) * (yMax - yMin),
    );
    const grid = [
      ...xTicks.map(
        (tick) =>
          `<line x1="${x(tick)}" y1="${margin.top}" x2="${x(tick)}" y2="${
            margin.top + plotH
          }" class="chart-grid-line"/><text x="${x(tick)}" y="${
            height - 18
          }" text-anchor="middle" class="chart-axis-text">${pct(tick, 1)}</text>`,
      ),
      ...yTicks.map(
        (tick) =>
          `<line x1="${margin.left}" y1="${y(tick)}" x2="${
            width - margin.right
          }" y2="${y(tick)}" class="chart-grid-line"/><text x="${margin.left - 10}" y="${
            y(tick) + 3
          }" text-anchor="end" class="chart-axis-text">${pct(tick, 0)}</text>`,
      ),
    ].join("");
    const points = rows
      .map((row) => {
        const category = experimentCategory(row);
        const radius = 7 + Math.min(9, Math.abs(row.sharpe) * 13);
        return `<g class="experiment-point" tabindex="0" data-experiment="${escapeHTML(
          row.name,
        )}" data-color="${categoryColor(category)}">
          <circle cx="${x(row.cagr)}" cy="${y(row.maxDrawdown)}" r="${radius}" fill="${categoryColor(
            category,
          )}" opacity="0.9"/>
          <text x="${x(row.cagr)}" y="${y(row.maxDrawdown) + 3}" text-anchor="middle" class="scatter-letter">${escapeHTML(
            row.name.slice(0, 1),
          )}</text>
        </g>`;
      })
      .join("");
    container.innerHTML = `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="实验风险收益散点图">
      ${grid}
      <text x="${margin.left + plotW / 2}" y="${height - 3}" text-anchor="middle" class="chart-axis-title">样本内年化收益率</text>
      <text x="15" y="${margin.top + plotH / 2}" text-anchor="middle" transform="rotate(-90 15 ${
        margin.top + plotH / 2
      })" class="chart-axis-title">最大回撤</text>
      ${points}
    </svg>`;
    $$(".experiment-point", container).forEach((point) => {
      const experiment = rows.find((row) => row.name === point.dataset.experiment);
      const show = (event) => {
        showTooltip(
          `<strong>${escapeHTML(experiment.name)}</strong>
           <span>年化 ${pct(experiment.cagr)}</span>
           <span>回撤 ${pct(experiment.maxDrawdown)}</span>
           <span>夏普 ${number(experiment.sharpe)}</span>
           <span>超额 ${pct(experiment.excessCagr)}</span>`,
          event.clientX || 0,
          event.clientY || 0,
        );
      };
      point.addEventListener("pointermove", show);
      point.addEventListener("pointerleave", hideTooltip);
      point.addEventListener("click", () => {
        state.selectedExperiment = experiment.name.slice(0, 1);
        renderExperimentTable();
      });
    });
  }

  function renderExperimentTable() {
    const filtered =
      state.experimentFilter === "all"
        ? DATA.experiments
        : DATA.experiments.filter(
            (experiment) => experimentCategory(experiment) === state.experimentFilter,
          );
    $("#experiment-table").innerHTML = `<table class="data-table">
      <thead><tr><th>编号</th><th>实验</th><th class="num">累计</th><th class="num">年化</th><th class="num">回撤</th><th class="num">夏普</th><th class="num">超额</th></tr></thead>
      <tbody>${filtered
        .map(
          (row) => `<tr data-select-experiment="${escapeHTML(row.name)}" class="${
            state.selectedExperiment === row.name.slice(0, 1) ? "is-selected-row" : ""
          }">
            <td><span class="table-badge ${
              state.selectedExperiment === row.name.slice(0, 1) ? "is-selected" : ""
            }">${escapeHTML(row.name.slice(0, 1))}</span></td>
            <td>${escapeHTML(row.name.slice(2))}</td>
            <td class="num ${row.totalReturn >= 0 ? "table-positive" : "table-negative"}">${pct(
              row.totalReturn,
            )}</td>
            <td class="num ${row.cagr >= 0 ? "table-positive" : "table-negative"}">${pct(
              row.cagr,
            )}</td>
            <td class="num table-negative">${pct(row.maxDrawdown)}</td>
            <td class="num">${number(row.sharpe)}</td>
            <td class="num ${row.excessCagr >= 0 ? "table-positive" : "table-negative"}">${pct(
              row.excessCagr,
            )}</td>
          </tr>`,
        )
        .join("")}</tbody>
    </table>`;
    $$("[data-select-experiment]", $("#experiment-table")).forEach((row) => {
      row.addEventListener("click", () => {
        state.selectedExperiment = row.dataset.selectExperiment.slice(0, 1);
        renderExperimentTable();
      });
    });
  }

  function renderGridTable() {
    $("#grid-table").innerHTML = `<table class="data-table">
      <thead><tr><th>配置</th><th class="num">持仓</th><th class="num">动量状态</th><th class="num">MA 窗口</th><th class="num">样本内年化</th><th class="num">最大回撤</th><th class="num">夏普</th><th class="num">超额年化</th></tr></thead>
      <tbody>${DATA.grid
        .map(
          (row, index) => `<tr>
            <td>${index === 0 ? '<span class="table-badge is-selected">选定</span> ' : ""}${escapeHTML(
              row.config,
            )}</td>
            <td class="num">${row.topN}</td>
            <td class="num">${row.momentum === 0 ? "关闭" : number(row.momentum)}</td>
            <td class="num">${row.maWindow}</td>
            <td class="num ${row.cagr >= 0 ? "table-positive" : "table-negative"}">${pct(
              row.cagr,
            )}</td>
            <td class="num table-negative">${pct(row.maxDrawdown)}</td>
            <td class="num">${number(row.sharpe)}</td>
            <td class="num ${row.excessCagr >= 0 ? "table-positive" : "table-negative"}">${pct(
              row.excessCagr,
            )}</td>
          </tr>`,
        )
        .join("")}</tbody>
    </table>`;
  }

  function renderExperiments() {
    scatterChart($("#experiment-scatter"));
    renderExperimentTable();
    renderGridTable();
  }

  function renderRobustness() {
    barChart($("#robust-yearly-chart"), {
      categories: DATA.metrics.yearly.map((row) => String(row.year)),
      series: [
        {
          label: "策略",
          color: COLORS.teal,
          values: DATA.metrics.yearly.map((row) => row.strategy),
        },
        {
          label: "沪深 300",
          color: COLORS.blue,
          values: DATA.metrics.yearly.map((row) => row.benchmark),
        },
      ],
      formatY: (value) => pct(value, 0),
      height: 280,
      ariaLabel: "稳健性分年度收益",
    });
    const years = DATA.dataQuality.by_year.slice(-7);
    $("#coverage-bars").innerHTML = years
      .map(
        (row) =>
          `<div class="coverage-row"><span>${row.year}</span><i style="--coverage:${(
            row.cover_ratio * 100
          ).toFixed(1)}%"></i><strong>${pctAbs(row.cover_ratio, 0)}</strong></div>`,
      )
      .join("");
  }

  function renderEvidence() {
    const labels = {
      open: "开盘价",
      amount: "成交额",
      turn: "换手率",
      pct_chg: "涨跌幅",
      pe_ttm: "PE_TTM",
      pb_mrq: "PB_MRQ",
      tradestatus: "交易状态",
      is_st: "ST 标记",
    };
    $("#field-coverage").innerHTML = Object.entries(DATA.dataQuality.field_coverage)
      .map(
        ([key, value]) =>
          `<div class="field-row"><span>${labels[key] || key}</span><i style="--coverage:${(
            value * 100
          ).toFixed(1)}%"></i><strong>${pctAbs(value, 1)}</strong></div>`,
      )
      .join("");
  }

  function downloadBlob(filename, content, type = "text/plain;charset=utf-8") {
    const blob = new Blob([content], { type });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  }

  function csvEscape(value) {
    const text = String(value ?? "");
    return /[",\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
  }

  function exportLabCsv() {
    const result = state.labResult;
    if (!result) return;
    const lines = ["date,strategy_nav,benchmark_nav,strategy_drawdown,benchmark_drawdown,exposure"];
    result.rows.forEach((row) => {
      lines.push(
        [
          row.date,
          row.strategy.toFixed(8),
          row.benchmark.toFixed(8),
          row.strategyDd.toFixed(8),
          row.benchmarkDd.toFixed(8),
          row.exposure.toFixed(8),
        ].join(","),
      );
    });
    downloadBlob(`qtrade_scenario_${result.metrics.start}_${result.metrics.end}.csv`, lines.join("\n"), "text/csv;charset=utf-8");
    toast("情景净值 CSV 已生成");
  }

  function exportLabJson() {
    const result = state.labResult;
    if (!result) return;
    const payload = {
      exportedAt: new Date().toISOString(),
      engine: result.engine,
      config: result.config,
      metrics: result.metrics,
      extraCost: result.extraCost,
      endingCapital: result.endingCapital,
      trades: result.trades,
      nav: result.rows,
    };
    downloadBlob(
      `qtrade_scenario_${result.metrics.start}_${result.metrics.end}.json`,
      JSON.stringify(payload, null, 2),
      "application/json;charset=utf-8",
    );
    toast("情景结果 JSON 已生成");
  }

  function exportEvidencePackage() {
    const payload = {
      project: "QTrade Research Lab",
      generatedAt: DATA.generatedAt,
      dataWindow: "2018-01-02 — 2026-11-27",
      metrics: DATA.metrics,
      config: DATA.config,
      factorIc: DATA.factorIc,
      experiments: DATA.experiments,
      dataQuality: DATA.dataQuality,
      audit: DATA.audit,
      currentScenario: state.labResult
        ? {
            config: state.labResult.config,
            metrics: state.labResult.metrics,
            extraCost: state.labResult.extraCost,
            endingCapital: state.labResult.endingCapital,
          }
        : null,
    };
    downloadBlob(
      `qtrade_evidence_${DATA.generatedAt}.json`,
      JSON.stringify(payload, null, 2),
      "application/json;charset=utf-8",
    );
    toast("冻结指标、实验与审计证据已导出");
  }

  function setupExports() {
    $("#quick-export").addEventListener("click", exportEvidencePackage);
    $("#export-lab-csv").addEventListener("click", exportLabCsv);
    $("#export-lab-json").addEventListener("click", exportLabJson);
  }

  function setupOverview() {
    $$("[data-overview-range]").forEach((button) => {
      button.addEventListener("click", () => {
        state.overviewRange = button.dataset.overviewRange;
        $$("[data-overview-range]").forEach((item) =>
          item.classList.toggle("is-active", item === button),
        );
        renderOverview();
      });
    });
  }

  function setupExperiments() {
    $$("[data-experiment-filter]").forEach((button) => {
      button.addEventListener("click", () => {
        state.experimentFilter = button.dataset.experimentFilter;
        $$("[data-experiment-filter]").forEach((item) =>
          item.classList.toggle("is-active", item === button),
        );
        renderExperimentTable();
      });
    });
  }

  function bootstrap() {
    setupOverview();
    setupLab();
    setupExperiments();
    setupExports();
    setupNavigation();
    renderOverview();
    renderStrategy();
    renderRobustness();
    renderEvidence();
    window.addEventListener(
      "resize",
      debounce(() => {
        renderViewCharts(state.view);
      }, 180),
    );
  }

  bootstrap();
})();

