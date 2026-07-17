"""Shared matplotlib helpers so every experiment notebook plots the same way."""

from __future__ import annotations

from typing import Any

import matplotlib.pyplot as plt


def bar_chart(
    labels: list[str],
    values: list[float],
    title: str,
    ylabel: str,
    ax: Any | None = None,
) -> Any:
    """Single-series bar chart with value labels on top of each bar."""
    if ax is None:
        _fig, ax = plt.subplots(figsize=(7, 4))
    bars = ax.bar(labels, values, color="#4C78A8")
    ax.set_title(title)
    ax.set_ylabel(ylabel)
    ax.margins(y=0.15)
    for b, v in zip(bars, values, strict=True):
        ax.text(b.get_x() + b.get_width() / 2, b.get_height(),
                f"{v:.3f}", ha="center", va="bottom", fontsize=9)
    ax.tick_params(axis="x", rotation=20)
    return ax


def line_chart(
    x: list[Any],
    series: dict[str, list[float]],
    title: str,
    xlabel: str,
    ylabel: str,
    ax: Any | None = None,
) -> Any:
    """Multi-series line chart (one line per key in `series`)."""
    if ax is None:
        _fig, ax = plt.subplots(figsize=(7, 4))
    for name, ys in series.items():
        ax.plot(x, ys, marker="o", label=name)
    ax.set_title(title)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.legend()
    return ax
