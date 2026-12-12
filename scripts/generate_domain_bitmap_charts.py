#!/usr/bin/env python3
"""Generate Capstone-style 300-DPI benchmark charts for borkert.dev:
  1. assets/charts/uscode_38m_domain_vs_568m.png
  2. assets/charts/wikipedia_35m_multivendor_bitmaps.png
"""

import json
import os
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT_DIR = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT_DIR / "assets" / "charts"
OUT_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Helvetica Neue", "Helvetica", "Arial", "DejaVu Sans"],
    "axes.edgecolor": "#CBD5E1",
    "axes.linewidth": 0.85,
    "xtick.color": "#334155",
    "ytick.color": "#64748B",
    "text.color": "#0F172A",
    "figure.facecolor": "#FFFFFF",
    "axes.facecolor": "#FFFFFF",
    "savefig.facecolor": "#FFFFFF",
    "savefig.dpi": 300,
})

NAVY = "#1E293B"
TEAL_SLATE = "#3F6E7A"
TEAL_ACCENT = "#0D9488"
SLATE_MUTED = "#64748B"
LIGHT_GREY = "#94A3B8"
PALE_GREY = "#CBD5E1"
WARN_RED = "#B91C1C"
TEXT_DARK = "#0F172A"
TEXT_MUTED = "#475569"


def style_ax(ax, keep_left=True, keep_bottom=True, y_grid=True):
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_visible(keep_left)
    ax.spines["bottom"].set_visible(keep_bottom)
    if keep_left:
        ax.spines["left"].set_color("#CBD5E1")
        ax.spines["left"].set_linewidth(0.85)
    if keep_bottom:
        ax.spines["bottom"].set_color("#CBD5E1")
        ax.spines["bottom"].set_linewidth(0.85)
    if y_grid:
        ax.grid(axis="y", color="#F1F5F9", linestyle="-", linewidth=0.85, zorder=0)
        ax.set_axisbelow(True)
    else:
        ax.grid(False)
    ax.tick_params(axis="both", which="both", length=3, color="#CBD5E1")


def add_spanning_arrow(ax, direction="higher", side="left", offset=0.135, text_gap=0.032, label=None, color=NAVY):
    if label is None:
        label = "Higher is better" if direction == "higher" else "Lower is better"
    x_pos = -offset if side == "left" else 1.0 + offset
    y_start, y_end = (0.02, 0.98) if direction == "higher" else (0.98, 0.02)

    ax.annotate(
        "",
        xy=(x_pos, y_end),
        xytext=(x_pos, y_start),
        xycoords="axes fraction",
        textcoords="axes fraction",
        arrowprops=dict(
            arrowstyle="-|>,head_length=0.55,head_width=0.32",
            color=color,
            lw=1.4,
            shrinkA=0,
            shrinkB=0,
        ),
        annotation_clip=False,
    )
    text_x = x_pos - text_gap if side == "left" else x_pos + text_gap
    rot = 90 if side == "left" else 270
    ax.text(
        text_x,
        0.5,
        label,
        transform=ax.transAxes,
        ha="center",
        va="center",
        rotation=rot,
        fontsize=8.6,
        fontweight="bold",
        color=color,
        clip_on=False,
    )


def build_chart_1_uscode():
    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(11.8, 4.25),
        gridspec_kw={"width_ratios": [1.22, 0.98], "wspace": 0.30}
    )

    arms = [
        "TF-IDF\nSparse (0M)",
        "Untuned\n33.2M",
        "BAAI/bge-m3\n(568M)",
        "Trained 38.1M\nDense",
        "38.1M + 80B\nBitmap",
        "38.1M + 0.9ms\nHybrid",
    ]
    overall_r1 = [54.9, 66.1, 69.4, 71.0, 70.9, 72.0]
    scenario_r1 = [30.5, 43.3, 49.0, 51.8, 51.5, 52.8]

    x = np.arange(len(arms))
    w = 0.35

    style_ax(ax1)
    ax1.bar(x - w / 2, overall_r1, width=w, color=NAVY, label="Overall Top-1 Accuracy (n=800)", zorder=3)
    ax1.bar(x + w / 2, scenario_r1, width=w, color=TEAL_SLATE, label="Plain-English Scenario Top-1 (n=400)", zorder=3)

    ax1.set_xticks(x)
    ax1.set_xticklabels(arms, fontsize=7.9, rotation=14, ha="right")
    for idx, tick in enumerate(ax1.get_xticklabels()):
        if idx >= 3:
            tick.set_fontweight("bold")
            tick.set_color(TEXT_DARK)
    ax1.set_ylim(0, 98)
    ax1.set_yticks([0, 20, 40, 60, 80])
    ax1.set_yticklabels(["0%", "20%", "40%", "60%", "80%"], fontsize=8.2)
    ax1.set_title("Top-1 Statutory Retrieval Accuracy (%)", loc="left", fontsize=10.2, fontweight="bold", color=TEXT_MUTED, pad=10)
    add_spanning_arrow(ax1, direction="higher", side="left", offset=0.125, text_gap=0.028, color=NAVY)

    for i in range(len(x)):
        fw = "bold" if i >= 3 else "normal"
        c1 = NAVY if i >= 3 else TEXT_MUTED
        c2 = TEAL_SLATE if i >= 3 else SLATE_MUTED
        ax1.text(x[i] - w / 2, overall_r1[i] + 1.3, f"{overall_r1[i]:.1f}", ha="center", va="bottom", fontsize=7.5, fontweight=fw, color=c1)
        ax1.text(x[i] + w / 2, scenario_r1[i] + 1.3, f"{scenario_r1[i]:.1f}", ha="center", va="bottom", fontsize=7.5, fontweight=fw, color=c2)

    ax1.legend(frameon=False, loc="upper left", fontsize=7.9)

    # Right Panel: Accuracy-Latency Pareto (Paired GPU Load p50 ms vs MRR@10)
    style_ax(ax2)
    ax2.grid(axis="x", color="#F1F5F9", linestyle="-", linewidth=0.85, zorder=0)

    pts = [
        # (lat_ms, mrr10, marker, size, color, label_txt, dx, dy, ha, fw)
        (7.75, 0.7239, "^", 78, LIGHT_GREY, "Untuned 33.2M\n(7.75 ms, 0.7239)", 0.42, 0.0005, "left", "normal"),
        (16.56, 0.7470, "D", 88, SLATE_MUTED, "BAAI/bge-m3 (568M)\n(16.56 ms, 0.7470)", -0.45, -0.0055, "right", "normal"),
        (8.16, 0.7651, "o", 118, NAVY, "Trained 38.1M Dense\n(8.16 ms, 0.7651 · 2.03x faster)", -0.25, 0.0082, "left", "bold"),
        (9.85, 0.7640, "s", 95, TEAL_ACCENT, "38.1M + 80B Bitmap\n(9.85 ms, 0.7640 · 97.8% recall)", 0.42, -0.0052, "left", "bold"),
        (9.22, 0.7809, "P", 128, TEAL_SLATE, "38.1M + 0.90 ms BM25+ Hybrid\n(9.22 ms, 0.7809)", 0.42, 0.0042, "left", "bold"),
    ]

    for lat, mrr, mk, sz, col, lbl, dx, dy, ha, fw in pts:
        ax2.scatter([lat], [mrr], marker=mk, s=sz, color=col, zorder=5, edgecolors="#FFFFFF", linewidths=0.85)
        ax2.text(lat + dx, mrr + dy, lbl, ha=ha, va="center", fontsize=7.5, fontweight=fw, color=TEXT_DARK if fw == "bold" else TEXT_MUTED, zorder=6)

    ax2.set_xlim(6.6, 18.2)
    ax2.set_ylim(0.712, 0.798)
    ax2.set_xticks([8, 10, 12, 14, 16, 18])
    ax2.set_xticklabels(["8 ms", "10 ms", "12 ms", "14 ms", "16 ms", "18 ms"], fontsize=8.1)
    ax2.set_yticks([0.72, 0.74, 0.76, 0.78])
    ax2.set_yticklabels(["0.72", "0.74", "0.76", "0.78"], fontsize=8.2)
    ax2.set_xlabel("Paired Load Median Query Latency (ms · Lower is better)", fontsize=8.3, color=TEXT_MUTED, labelpad=6)
    ax2.set_title("Accuracy-Latency Pareto (MRR@10 vs. Latency)", loc="left", fontsize=10.2, fontweight="bold", color=TEXT_MUTED, pad=10)
    add_spanning_arrow(ax2, direction="higher", side="left", offset=0.145, text_gap=0.032, label="MRR@10 · Higher is better", color=NAVY)

    fig.suptitle(
        "U.S. Code Statutory Search (51,634 Sections, 800 Held-Out Queries, Apple M5 Ultra)",
        x=0.04, y=0.965, ha="left", fontsize=12.2, fontweight="bold", color=TEXT_DARK
    )
    plt.subplots_adjust(left=0.085, right=0.98, top=0.80, bottom=0.20)
    out1 = OUT_DIR / "uscode_38m_domain_vs_568m.png"
    plt.savefig(out1)
    plt.close(fig)
    print(f"Wrote {out1}")


def build_chart_2_wikipedia(wiki_stats_path: str | None = None):
    models = [
        "bge-m3\n(568M)",
        "arctic-l-v2\n(568M)",
        "ModernBERT\n(149M)",
        "e5-large-v2\n(335M)",
        "nomic-v1.5\n(137M)",
        "Qwen3-0.6B\n(596M)",
        "Ours: 33.4M\n+ 64B Bitmap",
    ]
    passage_r1 = [80.2, 79.4, 76.0, 73.2, 73.0, 71.2, 71.6]
    article_r1 = [93.0, 93.0, 92.8, 93.2, 90.2, 89.8, 90.6]
    ram_gb = [72.1, 72.1, 54.1, 54.1, 72.1, 72.1, 2.25]
    build_hrs = [3.78, 3.80, 3.22, 2.40, 3.73, 10.86, 0.49]

    if wiki_stats_path and os.path.exists(wiki_stats_path):
        data = json.loads(Path(wiki_stats_path).read_text(encoding="utf-8"))
        if "chart_override" in data:
            co = data["chart_override"]
            models = co["models"]
            passage_r1 = co["passage_r1"]
            article_r1 = co["article_r1"]
            ram_gb = co["ram_gb"]
            build_hrs = co["build_hrs"]

    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(11.8, 4.35),
        gridspec_kw={"width_ratios": [1.24, 0.96], "wspace": 0.31}
    )

    x = np.arange(len(models))
    w = 0.36
    style_ax(ax1)
    for i in range(len(x)):
        is_ours = i == len(x) - 1
        lbl_p = "Passage Top-1 (%)" if i == 0 else None
        lbl_a = "Article Top-1 (%)" if i == 0 else None
        ec = TEAL_ACCENT if is_ours else "none"
        lw = 1.2 if is_ours else 0.0
        ax1.bar(x[i] - w / 2, passage_r1[i], width=w, color=NAVY, edgecolor=ec, linewidth=lw, label=lbl_p, zorder=3)
        ax1.bar(x[i] + w / 2, article_r1[i], width=w, color=TEAL_SLATE, edgecolor=ec, linewidth=lw, label=lbl_a, zorder=3)
        fw = "bold" if is_ours else "normal"
        ax1.text(x[i] - w / 2, passage_r1[i] + 1.3, f"{passage_r1[i]:.1f}", ha="center", va="bottom", fontsize=7.1, fontweight=fw, color=TEXT_DARK if is_ours else TEXT_MUTED)
        ax1.text(x[i] + w / 2, article_r1[i] + 1.3, f"{article_r1[i]:.1f}", ha="center", va="bottom", fontsize=7.1, fontweight=fw, color=TEAL_SLATE if is_ours else SLATE_MUTED)

    ax1.set_xticks(x)
    ax1.set_xticklabels(models, fontsize=7.7, rotation=16, ha="right")
    ax1.get_xticklabels()[-1].set_fontweight("bold")
    ax1.get_xticklabels()[-1].set_color(TEXT_DARK)
    ax1.set_ylim(0, 117)
    ax1.set_yticks([0, 25, 50, 75, 100])
    ax1.set_yticklabels(["0%", "25%", "50%", "75%", "100%"], fontsize=8.1)
    ax1.set_title("Multi-Vendor Wikipedia Retrieval (100k Slice, 500 Queries)", loc="left", fontsize=10.1, fontweight="bold", color=TEXT_MUTED, pad=10)
    add_spanning_arrow(ax1, direction="higher", side="left", offset=0.125, text_gap=0.028, color=NAVY)
    ax1.legend(frameon=False, loc="upper right", ncol=2, fontsize=7.8)

    # Right panel: 35.2M-Passage Pinned Index RAM (GB) & Build Hours
    style_ax(ax2)
    tiers = [
        "1024d FP16\n(Qwen3 / bge-m3 /\narctic-l / e5)",
        "768d FP16\n(ModernBERT /\nnomic-v1.5)",
        "384d FP16\n(arctic-embed-s\nFull Dense RAM)",
        "64B uint64 Bitmap\n+ NVMe SSD mmap\n(Our 35.2M Engine)",
    ]
    tier_ram = [72.10, 54.08, 27.04, 2.25]
    tier_cols = ["#FCA5A5", PALE_GREY, LIGHT_GREY, NAVY]
    tier_edges = [WARN_RED, "#94A3B8", "#64748B", NAVY]

    xt = np.arange(len(tiers))
    wt = 0.50
    ax2.axhline(64.0, color=WARN_RED, linestyle="--", linewidth=1.15, zorder=2)
    ax2.text(3.40, 65.5, "64 GB Server RAM Limit", ha="right", va="bottom", fontsize=7.7, fontweight="bold", color=WARN_RED)

    for i in range(len(xt)):
        ax2.bar(xt[i], tier_ram[i], width=wt, color=tier_cols[i], edgecolor=tier_edges[i], linewidth=0.85, zorder=3)

    ax2.text(xt[0], tier_ram[0] + 1.5, "72.1 GB\n(Spills 64 GB)", ha="center", va="bottom", fontsize=7.5, fontweight="bold", color=WARN_RED)
    ax2.text(xt[1], tier_ram[1] + 1.5, "54.1 GB (3.2-3.7h)", ha="center", va="bottom", fontsize=7.4, color=TEXT_MUTED)
    ax2.text(xt[2], tier_ram[2] + 1.5, "27.0 GB (12.0x)", ha="center", va="bottom", fontsize=7.4, color=TEXT_MUTED)
    ax2.text(xt[3], tier_ram[3] + 1.8, "2.25 GB RAM\n(32.0x smaller · 29m build)", ha="center", va="bottom", fontsize=7.6, fontweight="bold", color=NAVY)

    ax2.set_xticks(xt)
    ax2.set_xticklabels(tiers, fontsize=7.5)
    ax2.get_xticklabels()[-1].set_fontweight("bold")
    ax2.set_ylim(0, 90)
    ax2.set_yticks([0, 20, 40, 60, 80])
    ax2.set_yticklabels(["0 GB", "20 GB", "40 GB", "60 GB", "80 GB"], fontsize=8.1)
    ax2.set_title("Pinned Index RAM for All 35,206,650 Passages", loc="left", fontsize=10.1, fontweight="bold", color=TEXT_MUTED, pad=10)
    add_spanning_arrow(ax2, direction="lower", side="left", offset=0.145, text_gap=0.032, color=NAVY)

    fig.suptitle(
        "English Wikipedia at 35.2 Million Passages (6.41M Articles): Multi-Vendor Accuracy & 32x RAM Compression",
        x=0.04, y=0.965, ha="left", fontsize=12.0, fontweight="bold", color=TEXT_DARK
    )
    plt.subplots_adjust(left=0.085, right=0.98, top=0.80, bottom=0.22)
    out2 = OUT_DIR / "wikipedia_35m_multivendor_bitmaps.png"
    plt.savefig(out2)
    plt.close(fig)
    print(f"Wrote {out2}")


if __name__ == "__main__":
    import sys
    build_chart_1_uscode()
    build_chart_2_wikipedia(sys.argv[1] if len(sys.argv) > 1 else None)
