#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""K线图 + 买卖点标注公共工具（开发任务2 阶段2 子任务2）。

基于 matplotlib 手绘 K线（不依赖 mplfinance，减少外部依赖），提供：
    - OHLC 蜡烛图（A股惯例：红涨绿跌）+ 成交量副图
    - 买卖点 / 信号点标注

标注样式（marker_style='below_axis'，默认，用户阶段2 review 指定）：
    - 买卖/信号点：从对应 K 线底部(low) **向下画箭头**至价格轴底部，箭头头朝下、
      头下方标单字母（b=买入 / s=卖出 / A=首次放量大涨 / B=二次放量突破）。
      箭头起笔贴住 K 线、与该日 K 线垂直对齐，一眼可辨对应哪天
      （用户 review：箭头自 K 线底部一直往下画，即把原信号带箭头向上延长到 K 线底部）。
    - 图上 **不显示** 买卖实际价格；改在 **图表右侧外部图例** 列出：
      买入价(日期) / 每个卖出价(日期)+收益率；多个卖点则图例行相应增加。
      图例置于图外右侧，避免遮挡 K 线。

marker_style='on_price'（legacy）：原行为，marker 画在 K 线价格位并标注价格+日期。
仅 recall.py 之外如需旧样式时用；tiger 复盘默认走 below_axis。

设计为"与策略无关"的公共接口：调用方传入 dates/opens/highs/lows/closes 与一组
markers，本函数负责绘图落盘。

典型用法（tiger 策略复盘，below_axis）：
    plot_candlestick(
        dates, opens, highs, lows, closes, volumes,
        title=f'{code} {name} 信号日{b_date}',
        markers=[
            {'index': a_idx, 'kind': 'signal', 'tag': 'A', 'price': a_close},
            {'index': b_idx, 'kind': 'signal', 'tag': 'B', 'price': b_close},
            {'index': buy_idx, 'kind': 'buy',  'tag': 'b', 'price': buy_price},
            {'index': sell_idx, 'kind': 'sell', 'tag': 's', 'price': sell_price,
             'ret_pct': 2.37, 'sid': 'f2'},
        ],
        out_path='chart.png', marker_style='below_axis',
    )
"""
from __future__ import annotations
import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Union

import numpy as np

import matplotlib
matplotlib.use('Agg')  # 无显示环境（守护进程/服务器）也能保存图片
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

# CJK 字体：Windows 优先微软雅黑/黑体，避免中文标注显示为方框
matplotlib.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'SimSun', 'DejaVu Sans']
matplotlib.rcParams['axes.unicode_minus'] = False

# A股配色：涨红跌绿
_COLOR_UP = '#d32f2f'      # 涨（close>=open）
_COLOR_DOWN = '#2e7d32'    # 跌（close<open）
_COLOR_VOLUME_UP = '#e57373'
_COLOR_VOLUME_DOWN = '#81c784'

# marker 默认样式（按 kind）
_MARKER_STYLE: Dict[str, Dict[str, Any]] = {
    'buy':    {'color': '#d32f2f', 'marker': '^', 'size': 12, 'va': 'bottom'},  # 红色上三角
    'sell':   {'color': '#2e7d32', 'marker': 'v', 'size': 12, 'va': 'top'},     # 绿色下三角
    'signal': {'color': '#1565c0', 'marker': 'D', 'size': 9,  'va': 'bottom'},  # 蓝色菱形
    'note':   {'color': '#6a1b9a', 'marker': 'o', 'size': 8,  'va': 'bottom'},  # 紫色圆点
}


@dataclass
class Marker:
    """K线图上的一个标注点。"""
    index: int                       # 在 dates/opens/... 序列中的 0-based 下标
    kind: str = 'signal'             # 'buy' / 'sell' / 'signal' / 'note'
    label: str = ''                  # 标注文字（legacy on_price 用；below_axis 仅作 fallback）
    price: Optional[float] = None    # 标注价格（None=取该日 close）；below_axis 不在图上显示，仅入图例
    color: Optional[str] = None      # 覆盖默认颜色
    text: Optional[str] = None       # legacy 额外文本
    tag: Optional[str] = None        # below_axis 信号带里的单字母标签（b/s/A/B）；None=按 kind/label 推导
    ret_pct: Optional[float] = None  # 卖出收益率(%)，进入右下角图例（仅 sell 有意义）
    sid: Optional[str] = None        # 卖出标识(如 f1/f2/f3)，进入图例区分多个卖点


def _to_marker(m: Union[Dict[str, Any], Marker]) -> Marker:
    if isinstance(m, Marker):
        return m
    return Marker(
        index=int(m['index']),
        kind=m.get('kind', 'signal'),
        label=m.get('label', ''),
        price=m.get('price'),
        color=m.get('color'),
        text=m.get('text'),
        tag=m.get('tag'),
        ret_pct=m.get('ret_pct'),
        sid=m.get('sid'),
    )


def _fmt_date(d: str) -> str:
    """'2024-01-02' -> '01-02'；其它原样返回，避免横轴拥挤。"""
    if isinstance(d, str) and len(d) == 10 and d[4] == '-' and d[7] == '-':
        return d[5:]
    return str(d)


def _fmt_date_long(d: str) -> str:
    """'2024-01-02' -> '2024-01-02' 原样（图例里用全日期更清楚）。"""
    return str(d) if d is not None else ''


def _default_tag(m: Marker) -> str:
    """below_axis 信号带单字母标签：优先 tag，否则 buy->b / sell->s / signal 取 label 首字母。"""
    if m.tag:
        return m.tag
    if m.kind == 'buy':
        return 'b'
    if m.kind == 'sell':
        return 's'
    if m.label:
        c = m.label.strip()[:1]
        if c and c.isalnum():
            return c
    return '•'


def _make_axes(figsize: tuple, dpi: int, show_volume: bool, has_vol: bool):
    """构造 (主图 + 可选量副图)，sharex。用 constrained_layout（sharex 多轴不告警）。

    below_axis 标注直接画在价格主图上（从 K 线底部 low 向下延伸），不再单开信号带。
    """
    common = dict(figsize=figsize, dpi=dpi, sharex=True, layout='constrained')
    if show_volume and has_vol:
        fig, (ax, ax_vol) = plt.subplots(
            2, 1, **common,
            gridspec_kw={'height_ratios': [3, 1], 'hspace': 0.05})
    else:
        fig, ax = plt.subplots(**common)
        ax_vol = None
    return fig, ax, ax_vol


def _draw_candles(ax, x, opens, highs, lows, closes, n: int):
    """蜡烬实体 + 上下影线。"""
    width = 0.6
    for i in range(n):
        o, c, h, l = opens[i], closes[i], highs[i], lows[i]
        color = _COLOR_UP if c >= o else _COLOR_DOWN
        ax.vlines(x[i], l, h, color=color, linewidth=0.9, zorder=2)
        body_low, body_high = min(o, c), max(o, c)
        rect = Rectangle(
            (x[i] - width / 2, body_low), width, max(body_high - body_low, 0.001),
            facecolor=color, edgecolor=color, linewidth=0.8, zorder=3)
        ax.add_patch(rect)


def _draw_ma(ax, x, closes, n: int, ma_lines: List[int]):
    palette = ['#f57c00', '#1976d2', '#7b1fa2', '#00838f']
    for k, period in enumerate(ma_lines):
        if period <= 0 or period > n:
            continue
        ma = np.full(n, np.nan)
        for i in range(period - 1, n):
            ma[i] = float(np.mean(closes[i - period + 1:i + 1]))
        ax.plot(x, ma, color=palette[k % len(palette)], linewidth=1.2,
                alpha=0.9, label=f'MA{period}', zorder=4)
    ax.legend(loc='upper left', fontsize=9, framealpha=0.85)


def _draw_markers_on_price(ax, markers, dates, closes, n: int):
    """legacy: marker 画在 K 线价格位，标注 价格+日期。"""
    for m in markers:
        m = _to_marker(m)
        if m.index < 0 or m.index >= n:
            continue
        style = _MARKER_STYLE.get(m.kind, _MARKER_STYLE['signal'])
        color = m.color or style['color']
        price = m.price if m.price is not None else float(closes[m.index])
        ax.scatter([m.index], [price], color=color,
                   marker=style['marker'], s=style['size'] ** 2,
                   zorder=6, edgecolors='white', linewidths=0.8)
        date_str = _fmt_date(dates[m.index]) if m.index < len(dates) else str(m.index)
        text_parts = [m.text or m.label] if (m.text or m.label) else []
        text_parts.append(f'{price:.2f}')
        text_parts.append(date_str)
        txt = '\n'.join(text_parts)
        offset_y = 8 if style['va'] == 'bottom' else -8
        ax.annotate(
            txt, xy=(m.index, price),
            xytext=(0, offset_y), textcoords='offset points',
            ha='center', va=style['va'], fontsize=8.5, color=color,
            fontweight='bold',
            bbox=dict(boxstyle='round,pad=0.25', facecolor='white',
                      edgecolor=color, alpha=0.85, linewidth=0.7),
            arrowprops=dict(arrowstyle='-', color=color, lw=0.7),
            zorder=7)


def _draw_markers_below(ax, markers, dates, lows, highs, closes, n: int, fig):
    """below_axis: 在价格主图上，从每根标记 K 线的底部(low)向下画箭头至价格轴底部，
    箭头头朝下、头下方标单字母(b/s/A/B)；价格/收益入图表右侧外图例(fig.text)。

    关键(用户 review)：箭头自 K 线底部 low 起笔、一直往下画，顶端贴住对应 K 线、
    垂直对齐，一眼可辨对应哪天--替代旧"信号带分离箭头看不清对应哪天"。
    底部留白区(ylo 下方)容纳箭头头+字母标签，不遮挡 K 线。
    """
    ylo = float(np.min(lows))
    yhi = float(np.max(highs))
    span = max(yhi - ylo, 1e-9)
    y_head = ylo - 0.08 * span     # 箭头头位置
    y_lab = ylo - 0.16 * span      # 字母标签位置(头下方)
    ax.set_ylim(ylo - 0.24 * span, yhi + 0.05 * span)

    buy_m: Optional[Marker] = None
    sell_ms: List[Marker] = []

    for m in markers:
        m = _to_marker(m)
        if m.index < 0 or m.index >= n:
            continue
        style = _MARKER_STYLE.get(m.kind, _MARKER_STYLE['signal'])
        color = m.color or style['color']
        xi = m.index
        y_top = float(lows[xi])   # K 线底部(当日最低价)

        # 从 K 线底部 low 向下画箭头至 y_head(头朝下)
        ax.annotate(
            '', xy=(xi, y_head), xytext=(xi, y_top),
            arrowprops=dict(arrowstyle='-|>', color=color, lw=1.6,
                            mutation_scale=14, shrinkA=0, shrinkB=0),
            zorder=5)
        # 顶端贴 K 线底部的小圆点(强调起笔于该 K 线)
        ax.scatter([xi], [y_top], color=color, s=24, zorder=6,
                   edgecolors='white', linewidths=0.5)
        # 头下方单字母标签(白底圆角，避免与网格/线混淆)
        ax.text(xi, y_lab, _default_tag(m), ha='center', va='center',
                fontsize=10, fontweight='bold', color=color, zorder=7,
                bbox=dict(boxstyle='round,pad=0.18', facecolor='white',
                          edgecolor=color, alpha=0.9, linewidth=0.7))

        if m.kind == 'buy' and buy_m is None:
            buy_m = m
        elif m.kind == 'sell':
            sell_ms.append(m)

    # ---- 右上角图例：买入价 + 各卖点价/收益（多卖点多行）----
    lines: List[str] = []
    if buy_m is not None:
        bp = buy_m.price if buy_m.price is not None else float(closes[buy_m.index])
        bd = _fmt_date_long(dates[buy_m.index]) if buy_m.index < len(dates) else ''
        lines.append(f"买入: {bp:.2f}  {bd}")
    for m in sell_ms:
        sp = m.price if m.price is not None else float(closes[m.index])
        sd = _fmt_date_long(dates[m.index]) if m.index < len(dates) else ''
        ret_str = f"  {m.ret_pct:+.2f}%" if m.ret_pct is not None else ""
        prefix = f"卖出{m.sid}" if m.sid else "卖出"
        lines.append(f"{prefix}: {sp:.2f}  {sd}{ret_str}")

    if lines:
        legend_text = '\n'.join(lines)
        # 图例放在图表右侧外部(fig.text，figure 坐标)，不进入价格主图、不遮挡 K 线。
        # 主图布局由 plot_candlestick 经 layout rect 压到 figure 左 74%，右侧留给本图例。
        fig.text(
            0.755, 0.5, legend_text,
            ha='left', va='center', fontsize=9.5,
            bbox=dict(boxstyle='round,pad=0.5', facecolor='white',
                      edgecolor='#888', alpha=0.95, linewidth=0.8),
            zorder=10)


def plot_candlestick(
    dates: Sequence[str],
    opens: Sequence[float],
    highs: Sequence[float],
    lows: Sequence[float],
    closes: Sequence[float],
    volumes: Optional[Sequence[float]] = None,
    *,
    title: str = '',
    markers: Optional[List[Union[Dict[str, Any], Marker]]] = None,
    out_path: Optional[str] = None,
    figsize: tuple = (12, 7),
    dpi: int = 110,
    show_volume: bool = True,
    ma_lines: Optional[List[int]] = None,
    marker_style: str = 'below_axis',
    hyperparams: Optional[str] = None,
) -> Optional[str]:
    """绘制 K线图并标注买卖/信号点，保存 PNG。

    Args:
        dates/opens/highs/lows/closes: 同长序列（K线数据）。
        volumes: 成交量序列；None 或与 closes 不同长则不画副图。
        title: 图主标题（suptitle，置顶）。
        markers: 标注点列表（dict 或 Marker）。below_axis 模式用 tag/b/s/A/B、
                 sell 带 ret_pct/sid 进图例；on_price 模式用 label/price 标在 K 线上。
        out_path: 保存路径；None 则不保存（返回 None）。目录自动创建。
        show_volume: 是否画成交量副图。
        ma_lines: 可选，如 [5,20,60] 在主图叠加这些周期的收盘均线。
        marker_style: 'below_axis'(默认，箭头在 x 轴下方+右下角图例) 或 'on_price'(legacy)。
        hyperparams: 可选，策略全部超参数串（多行），作为表头副标题置于主标题下方。
                     调用方负责拼好（如 recall._hyperparam_str）；None 则不显示。

    Returns:
        保存路径（out_path 为 None 时返回 None）。
    """
    n = len(closes)
    if n == 0:
        return None
    opens = np.asarray(opens, dtype=float)
    highs = np.asarray(highs, dtype=float)
    lows = np.asarray(lows, dtype=float)
    closes = np.asarray(closes, dtype=float)
    x = np.arange(n)

    has_vol = volumes is not None and len(volumes) == n
    if has_vol:
        volumes = np.asarray(volumes, dtype=float)

    fig, ax, ax_vol = _make_axes(figsize, dpi, show_volume, has_vol)

    # 蜡烛图
    _draw_candles(ax, x, opens, highs, lows, closes, n)

    # 均线
    if ma_lines:
        _draw_ma(ax, x, closes, n, ma_lines)

    # 标注
    if markers:
        if marker_style == 'below_axis':
            # 图例外置右侧：把主图+量图布局压到 figure 左 74%，右侧 26% 给 fig.text 图例
            try:
                fig.get_layout_engine().set(rect=(0.0, 0.0, 0.74, 1.0))
            except Exception:
                pass
            _draw_markers_below(ax, markers, dates, lows, highs, closes, n, fig)
        else:
            _draw_markers_on_price(ax, markers, dates, closes, n)

    # 表头：主标题置顶(suptitle) + 超参数副标题(ax.set_title)，构成图头
    fig.suptitle(title, fontsize=13, fontweight='bold')
    if hyperparams:
        ax.set_title(hyperparams, fontsize=7.5, fontfamily='monospace',
                     color='#444', pad=4)
    ax.set_ylabel('价格', fontsize=10)
    ax.grid(True, axis='y', linestyle='--', alpha=0.35)
    ax.set_xlim(-0.5, n - 0.5)

    # 成交量副图
    if ax_vol is not None:
        width = 0.6
        for i in range(n):
            c = closes[i]
            color = _COLOR_VOLUME_UP if c >= opens[i] else _COLOR_VOLUME_DOWN
            ax_vol.bar(x[i], volumes[i], width=width, color=color, alpha=0.8)
        ax_vol.set_ylabel('成交量', fontsize=9)
        ax_vol.grid(True, axis='y', linestyle='--', alpha=0.3)
        ax_vol.set_xlim(-0.5, n - 0.5)

    # x 轴日期刻度（稀疏，避免拥挤）放在最底层轴
    bottom_ax = ax_vol if ax_vol is not None else ax
    tick_step = max(1, n // 12)
    tick_idx = list(range(0, n, tick_step))
    if tick_idx and tick_idx[-1] != n - 1:
        tick_idx.append(n - 1)
    bottom_ax.set_xticks(tick_idx)
    bottom_ax.set_xticklabels(
        [_fmt_date(dates[i]) if i < len(dates) else '' for i in tick_idx],
        rotation=30, ha='right', fontsize=8.5)

    # constrained_layout 已处理布局，不再 tight_layout（避免 sharex 多轴告警）
    if out_path:
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        fig.savefig(out_path, dpi=dpi, bbox_inches='tight')
        plt.close(fig)
        return out_path
    plt.close(fig)
    return None


def plot_equity_curve(curve: Sequence[float], dates: Optional[Sequence[str]] = None,
                     title: str = '净值曲线', out_path: Optional[str] = None,
                     figsize=(11, 5), dpi: int = 110) -> Optional[str]:
    """简单净值曲线（复利净值，起点=1.0）。供回测汇总页使用。"""
    n = len(curve)
    if n == 0:
        return None
    fig, ax = plt.subplots(figsize=figsize, dpi=dpi)
    x = np.arange(n)
    ax.plot(x, curve, color='#1565c0', linewidth=1.6)
    ax.fill_between(x, 1.0, curve, where=np.asarray(curve) >= 1.0,
                    color='#1565c0', alpha=0.12)
    ax.fill_between(x, 1.0, curve, where=np.asarray(curve) < 1.0,
                    color='#d32f2f', alpha=0.12)
    ax.axhline(1.0, color='#888', linewidth=0.8, linestyle='--')
    ax.set_title(title, fontsize=12, fontweight='bold')
    ax.set_ylabel('净值', fontsize=10)
    ax.grid(True, axis='y', linestyle='--', alpha=0.35)
    if dates and len(dates) == n:
        step = max(1, n // 10)
        ax.set_xticks(range(0, n, step))
        ax.set_xticklabels([_fmt_date(dates[i]) for i in range(0, n, step)],
                           rotation=30, ha='right', fontsize=8.5)
    fig.tight_layout()
    if out_path:
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        fig.savefig(out_path, dpi=dpi, bbox_inches='tight')
        plt.close(fig)
        return out_path
    plt.close(fig)
    return None
