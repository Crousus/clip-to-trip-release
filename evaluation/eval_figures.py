"""
New figures for the restructured Evaluation chapter.

Generates:
  - corpus_fig_4_places_per_video.png  Stacked-percent horizontal bars (one
                                       per dataset) over the buckets
                                       {1, 2-3, 4-9, 10+} places per relevant
                                       video. Replaces the unreadable 1x6
                                       small-multiples bar grid produced by
                                       `corpus_stats.py` and the intermediate
                                       ECDF / table attempts.
  - corpus_fig_5_videos_per_place.png  Same encoding, applied to the
                                       videos-per-place axis. Buckets
                                       {1, 2-3, 4-9, 10+} videos per unique
                                       geocoded place.
  - corpus_fig_6_lorenz.png       Lorenz curves of videos-per-place for the three
                                  countries on a single panel, with Gini annotations.
  - corpus_fig_7_topk.png         Top-K concentration bar chart per country (10/20/50).
  - corpus_fig_funnel.png         2x3 grid of Sankey-style funnels (one per dataset)
                                  from raw place records to unique verified IDs.

Note: fig_4 and fig_5 are also written by `corpus_stats.py` in the
travel-buddy-clean repo, but as 1x6 bar-chart grids. The stacked-percent
versions produced here overwrite those files. If `corpus_stats.py` is
rerun, the bar-grid versions return and this script must be rerun to
restore the chapter's figures.

Run from base conda env:
    cd /home/johannes/projects/thesis-paper/planning
    python eval_figures.py
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Polygon, Rectangle
import numpy as np

from eval_stats import (
    DATA_DIR, COUNTRIES, COUNTRY_LABEL,
    expand_distribution, gini, top_k_concentration, lorenz_points,
    load_sanitized_ta_ctt,
)

DATASETS_FUNNEL = ("korea", "italy", "switzerland", "seoul", "rome", "zurich")
DATASET_LABEL = {
    "korea":       "Korea",
    "italy":       "Italy",
    "switzerland": "Switzerland",
    "seoul":       "Seoul",
    "rome":        "Rome",
    "zurich":      "Zurich",
}
FUNNEL_STAGES = (
    ("analyzed_by_gemini",  "Videos analysed"),
    ("raw_place_docs",      "Raw place records"),
    ("relevant_place_docs", "Relevant"),
    ("verified_places",     "Strict-verified"),
    ("unique_place_ids",    "Unique place IDs"),
)
# Index of the first stage that should be the denominator for retention %
# annotations. The transition from analysed videos to raw place records is
# an expansion (multiple places per video), so a "retention" percentage
# does not make sense there and is skipped.
FUNNEL_PCT_FROM = 1

OUT_DIR = Path("/home/johannes/projects/thesis-paper/typst-version/aio-studi-and-thesis/assets/images")

# Paired-hue palette: each country and its dominant-city scope share a hue
# at different lightness, so the dual-scope structure is visually obvious
# in any chart that plots multiple datasets on the same axis. Hues chosen
# from a colorblind-considerate set (blue / orange / purple).
COLORS = {
    "korea":       "#1f78b4",  # dark blue
    "seoul":       "#a6cee3",  # light blue
    "italy":       "#e6550d",  # dark orange
    "rome":        "#fdbf6f",  # light orange
    "switzerland": "#6a3d9a",  # dark purple
    "zurich":      "#cab2d6",  # light purple
}

plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                     "text.usetex": False})


MULT_BUCKET_EDGES = (1, 2, 4, 10, 10**6)
MULT_BUCKET_LABELS = ("1", "2-3", "4-9", "10+")
# Lightening factors applied to each dataset's base hue, darker -> lighter
# across the four buckets. Within one bar the four shades form a smooth
# tonal ramp so the bucket ordering is readable at a glance.
MULT_BUCKET_SHADES = (1.0, 0.78, 0.55, 0.32)


def _lighten(hex_color: str, factor: float) -> str:
    """Blend hex_color toward white. factor=1 returns the original, factor=0
    returns pure white. Used to derive bucket shades within a single dataset
    hue so the stacked bar reads as a tonal ramp."""
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    r = int(r * factor + 255 * (1 - factor))
    g = int(g * factor + 255 * (1 - factor))
    b = int(b * factor + 255 * (1 - factor))
    return f"#{r:02x}{g:02x}{b:02x}"


def _bucket_shares(flat, edges=MULT_BUCKET_EDGES):
    arr = np.array(flat)
    n = len(arr)
    if n == 0:
        return [0.0] * (len(edges) - 1)
    return [((arr >= edges[i]) & (arr < edges[i + 1])).sum() / n
            for i in range(len(edges) - 1)]


def _fig_multiplicity_stacked(corpus, field, out_path, title):
    """Horizontal stacked-percent bars, one per dataset, over the multiplicity
    buckets defined by MULT_BUCKET_EDGES. Each dataset uses its own base hue;
    buckets within a bar share that hue at descending saturation. Every
    segment is labelled; sub-1.2 % segments are annotated above the bar
    with a small leader tick so no bucket is unlabelled."""
    fig, ax = plt.subplots(figsize=(9, 4.2))
    y_positions = list(range(len(DATASETS_FUNNEL)))[::-1]

    for y, ds in zip(y_positions, DATASETS_FUNNEL):
        dist = corpus["multiplicity"][ds][field]["distribution"]
        flat = expand_distribution(dist)
        shares = _bucket_shares(flat)
        left = 0.0
        base = COLORS[ds]
        for shade, share in zip(MULT_BUCKET_SHADES, shares):
            color = _lighten(base, shade)
            ax.barh(y, share, left=left, color=color,
                    edgecolor="white", linewidth=1.2)
            pct = share * 100
            label = f"{pct:.1f}%" if pct < 10 else f"{int(round(pct))}%"
            txt_color = "white" if _luminance(color) < 0.55 else "black"
            if share >= 0.05:
                ax.text(left + share / 2, y, label, ha="center", va="center",
                        fontsize=10, color=txt_color, fontweight="bold")
            elif share >= 0.012:
                ax.text(left + share / 2, y, label, ha="center", va="center",
                        fontsize=7.5, color=txt_color, fontweight="bold")
            elif share > 0:
                ax.text(left + share / 2, y + 0.36, label, ha="center",
                        va="bottom", fontsize=7.5, color="#444")
                ax.plot([left + share / 2, left + share / 2],
                        [y + 0.20, y + 0.35], color="#777", linewidth=0.6)
            left += share

    ax.set_yticks(y_positions)
    ax.set_yticklabels([DATASET_LABEL[d] for d in DATASETS_FUNNEL])
    ax.set_xlim(0, 1)
    ax.set_xticks([0, 0.25, 0.5, 0.75, 1.0])
    ax.set_xticklabels(["0%", "25%", "50%", "75%", "100%"])
    ax.set_xlabel("Share of items")
    ax.set_title(title, fontsize=11, pad=10)
    ax.set_ylim(-0.7, len(DATASETS_FUNNEL) - 0.3)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)

    # Bucket legend in grey shades so it reads as a bucket key, not a dataset key.
    legend_handles = [plt.Rectangle((0, 0), 1, 1, color=_lighten("#555555", s))
                      for s in MULT_BUCKET_SHADES]
    ax.legend(legend_handles, MULT_BUCKET_LABELS, loc="lower right", ncol=4,
              bbox_to_anchor=(1.0, -0.28), frameon=False, fontsize=10)
    fig.tight_layout()
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved {out_path}")


def fig_places_per_video_stacked(corpus):
    _fig_multiplicity_stacked(
        corpus,
        field="places_per_video",
        out_path=OUT_DIR / "corpus_fig_4_places_per_video.png",
        title="Places extracted per relevant video, share by bucket",
    )


def fig_videos_per_place_stacked(corpus):
    _fig_multiplicity_stacked(
        corpus,
        field="videos_per_place",
        out_path=OUT_DIR / "corpus_fig_5_videos_per_place.png",
        title="Videos per unique geocoded place, share by bucket",
    )


def main():
    with (DATA_DIR / "corpus_summary.json").open() as fh:
        corpus = json.load(fh)

    fig_places_per_video_stacked(corpus)
    fig_videos_per_place_stacked(corpus)

    # --- Figure 6: Lorenz curves ---
    fig, ax = plt.subplots(figsize=(6, 5))
    for c in COUNTRIES:
        dist = corpus["multiplicity"][c]["videos_per_place"]["distribution"]
        flat = expand_distribution(dist)
        x, y = lorenz_points(flat)
        g = gini(flat)
        ax.plot(x, y, color=COLORS[c], linewidth=2,
                label=f"{COUNTRY_LABEL[c]} (Gini = {g:.3f})")
    ax.plot([0, 1], [0, 1], color="gray", linestyle="--", linewidth=1, label="Equality (Gini = 0)")
    ax.set_xlabel("Cumulative share of unique places (sorted ascending)")
    ax.set_ylabel("Cumulative share of video records")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.legend(loc="upper left")
    ax.grid(alpha=0.3)
    fig.tight_layout()
    out_path = OUT_DIR / "corpus_fig_6_lorenz.png"
    fig.savefig(out_path, dpi=300)
    plt.close(fig)
    print(f"Saved {out_path}")

    # --- Figure 7: Top-K concentration ---
    ks = (10, 20, 50)
    fig, ax = plt.subplots(figsize=(7, 4))
    x = np.arange(len(ks))
    n = len(COUNTRIES)
    w = 0.8 / n
    for i, c in enumerate(COUNTRIES):
        dist = corpus["multiplicity"][c]["videos_per_place"]["distribution"]
        topk = top_k_concentration(dist, ks=ks)
        vals = [100 * topk[k] for k in ks]
        ax.bar(x + (i - n / 2 + 0.5) * w, vals, w,
               color=COLORS[c], label=COUNTRY_LABEL[c])
    ax.set_xticks(x)
    ax.set_xticklabels([f"Top {k}" for k in ks])
    ax.set_ylabel("Share of video records (%)")
    ax.set_ylim(0, 100)
    ax.legend()
    ax.grid(alpha=0.3, axis="y")
    fig.tight_layout()
    out_path = OUT_DIR / "corpus_fig_7_topk.png"
    fig.savefig(out_path, dpi=300)
    plt.close(fig)
    print(f"Saved {out_path}")


def _luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16) / 255, int(h[2:4], 16) / 255, int(h[4:6], 16) / 255
    return 0.299 * r + 0.587 * g + 0.114 * b


def _draw_funnel_panel(ax, counts, labels, color, global_max, pct_from=0):
    """Draw a vertical Sankey-style funnel on `ax`.

    Each stage = a centered horizontal bar with width proportional to count
    (normalized by `global_max` so panels are comparable across the grid).
    Adjacent stages are connected by a trapezoid in the dataset color.
    """
    n = len(counts)
    bar_h = 0.30
    y_positions = [n - 1 - i for i in range(n)]

    # Pick readable text color for in-bar count labels. Pastel city colors
    # need dark text; saturated country colors need white.
    on_bar_text = "white" if _luminance(color) < 0.6 else "black"

    # Reserve x in [-0.5, 0.5] for the funnel; labels live outside.
    widths = [0.85 * c / global_max for c in counts]

    # Trapezoid flows between consecutive stages.
    for i in range(n - 1):
        w_top = widths[i]
        w_bot = widths[i + 1]
        y_top = y_positions[i] - bar_h / 2
        y_bot = y_positions[i + 1] + bar_h / 2
        flow = Polygon(
            [
                (-w_top / 2, y_top),
                ( w_top / 2, y_top),
                ( w_bot / 2, y_bot),
                (-w_bot / 2, y_bot),
            ],
            facecolor=color, alpha=0.65, edgecolor="none",
        )
        ax.add_patch(flow)

    # Stage bars on top of the flows.
    for i, (c, lbl, w, y) in enumerate(zip(counts, labels, widths, y_positions)):
        ax.add_patch(Rectangle(
            (-w / 2, y - bar_h / 2), w, bar_h,
            facecolor=color, edgecolor="white", linewidth=0.8,
        ))
        # Count label inside when bar wide enough, else outside (right).
        if w >= 0.18:
            ax.text(0, y, f"{c:,}", ha="center", va="center",
                    fontsize=11, color=on_bar_text, fontweight="bold")
        else:
            ax.text(w / 2 + 0.02, y, f"{c:,}", ha="left", va="center",
                    fontsize=11, color="black", fontweight="bold")
        # Stage label on the left, flush right against the funnel area.
        ax.text(-0.48, y, lbl, ha="right", va="center", fontsize=10.5)

    # Retention annotation between consecutive stages (right side, outside the funnel).
    # Skipped for the videos -> raw-records transition (expansion, not retention).
    for i in range(pct_from, n - 1):
        if counts[i] == 0:
            continue
        kept_pct = 100.0 * counts[i + 1] / counts[i]
        y_mid = (y_positions[i] + y_positions[i + 1]) / 2
        ax.text(0.55, y_mid, f"{kept_pct:.0f} %", ha="left", va="center",
                fontsize=11, color="#444", fontweight="bold")

    ax.set_xlim(-1.05, 0.85)
    ax.set_ylim(-0.5, n - 0.5)
    ax.set_xticks([])
    ax.set_yticks([])
    for spine in ax.spines.values():
        spine.set_visible(False)


def fig_funnel(corpus):
    """6-panel grid (2 rows x 3 cols) of Sankey-style funnels."""
    keys = [k for k, _ in FUNNEL_STAGES]
    funnel_block = corpus["funnel"]
    dedup_block = corpus["deduplication"]

    counts_by_ds = {}
    for ds in DATASETS_FUNNEL:
        f = funnel_block[ds]
        d = dedup_block[ds]
        # Stage values: videos analysed, raw, relevant, verified, unique.
        counts_by_ds[ds] = [
            f["analyzed_by_gemini"],
            f["raw_place_docs"],
            f["relevant_place_docs"],
            f["verified_places"],
            d["unique_place_ids"],
        ]

    global_max = max(max(v) for v in counts_by_ds.values())

    fig, axes = plt.subplots(2, 3, figsize=(12.5, 8.4))
    labels = [lbl for _, lbl in FUNNEL_STAGES]

    # Map each city back to its country partner so the panel title uses the
    # darker hue from the same family (keeps the country/city visual pairing
    # but avoids unreadable light-purple/light-orange titles on white).
    title_color_key = {
        "korea": "korea", "italy": "italy", "switzerland": "switzerland",
        "seoul": "korea", "rome": "italy",  "zurich":      "switzerland",
    }
    for ax, ds in zip(axes.flat, DATASETS_FUNNEL):
        bar_color = COLORS[ds]
        title_color = COLORS[title_color_key[ds]]
        _draw_funnel_panel(ax, counts_by_ds[ds], labels, bar_color, global_max,
                           pct_from=FUNNEL_PCT_FROM)
        # Center the title over the funnel bars (x=0 in data coords), not the
        # full axis width which includes side labels. x=0 maps to ~0.553 in
        # axes coords given xlim=(-1.05, 0.85).
        funnel_center_ax = (0 - (-1.05)) / (0.85 - (-1.05))
        ax.text(funnel_center_ax, 1.02, DATASET_LABEL[ds], fontsize=13,
                color=title_color, fontweight="bold", ha="center", va="bottom",
                transform=ax.transAxes)

    fig.tight_layout()
    out_path = OUT_DIR / "corpus_fig_funnel.png"
    fig.savefig(out_path, dpi=300)
    plt.close(fig)
    print(f"Saved {out_path}")


def _wilson_ci(x: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson 95 % CI on a binomial proportion, returned as percentage bounds."""
    if n == 0:
        return 0.0, 0.0
    p = x / n
    denom = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = (z / denom) * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return 100 * (center - half), 100 * (center + half)


def _draw_segment(ax, y, left, share, color, height, label_fs, inline_min):
    """Draw one stacked segment; label it inline when it is wide enough.

    Returns ``(new_left, callout)``. A wide segment is labelled inline (centred,
    same font size as every other label). A narrow segment cannot hold its label
    without overflowing into the neighbouring segment (or clipping at the x=0
    axis edge for the leftmost segment), so its label is deferred: ``callout`` is
    ``(center_x, text)`` and the caller places it outside the bar with a leader
    line. Wide segments return ``callout = None``.
    """
    if share <= 0:
        return left, None
    ax.barh(y, share, left=left, color=color, edgecolor="white", linewidth=1.2,
            height=height)
    pct = share * 100
    txt = f"{pct:.1f} %" if pct < 10 else f"{int(round(pct))} %"
    cx = left + share / 2
    if share >= inline_min:
        txt_color = "white" if _luminance(color) < 0.55 else "#1a1a1a"
        ax.text(cx, y, txt, ha="center", va="center",
                fontsize=label_fs, color=txt_color, fontweight="bold")
        return left + share, None
    return left + share, (cx, txt)


def _destination_n(block: dict, *keys: str) -> int:
    """Read a destination denominator from eval_stats.json with legacy fallback."""
    for key in keys:
        if key in block:
            return int(block[key])
    raise KeyError(f"missing destination denominator; tried {keys}")


def fig_eq2_hero():
    """EQ2 hero figure: city and country TripAdvisor tier breakdown.

    Six rows grouped in three pairs (Korea/Seoul, Italy/Rome, Switzerland/Zurich).
    Country rows use the dark hue; city rows use the light hue from the paired
    palette. Within each pair a small gap separates country from city; a larger
    gap separates pairs. Each bar is annotated with the unlisted share
    and its destination count; the corpus is enumerated, so no sampling interval
    is shown.
    """
    stats = json.loads((Path(__file__).parent / "eval_stats.json").read_text())

    # Pairs listed top-to-bottom as they should read; reversed when assigning y.
    pairs = [
        ("korea",       "seoul"),
        ("italy",       "rome"),
        ("switzerland", "zurich"),
    ]
    tier_shades = {"mainstream": 1.00, "niche": 0.65, "social_exclusive": 0.32}

    bar_h = 0.62
    within_gap = 0.14   # gap between country and city within a pair
    pair_gap   = 0.52   # gap between pairs

    # One font size for every percentage label (inline and outside callouts) so
    # the smaller tiers do not read as a different size from the wide ones. A
    # segment narrower than this share cannot hold its label inline, so the
    # label is drawn outside the bar instead (see callout handling below).
    label_fs = 10
    inline_min = 0.09

    # Build rows bottom-to-top (matplotlib y=0 is bottom).
    rows = []  # (key, is_country, y)
    y = 0.0
    for country, city in reversed(pairs):
        rows.append((city,    False, y)); y += bar_h + within_gap
        rows.append((country, True,  y)); y += bar_h + pair_gap

    fig, ax = plt.subplots(figsize=(10.0, 5.4))

    for key, is_country, yy in rows:
        color = COLORS[key]
        tiers = stats["country_direct"][key] if is_country else stats[key]["ta_tiers"]
        n = _destination_n(tiers, "ctt_destination_n", "ctt_destinations_n", "ctt_n")
        # Both city and country tier blocks carry explicit per-tier counts; read
        # them directly rather than reconstructing counts from rounded percentages.
        mainstream_n = tiers["mainstream"]["n"]
        niche_n      = tiers["niche"]["n"]
        social_n     = tiers["social_exclusive"]["n"]

        left = 0.0
        callouts = []  # (center_x, text) for segments too narrow to label inline
        for seg_count, shade_key in (
            (mainstream_n, "mainstream"),
            (niche_n,      "niche"),
            (social_n,     "social_exclusive"),
        ):
            left, callout = _draw_segment(
                ax, yy, left, seg_count / n,
                _lighten(color, tier_shades[shade_key]),
                bar_h, label_fs, inline_min)
            if callout is not None:
                callouts.append(callout)

        # Place narrow-segment labels outside the bar with a short leader line:
        # country rows label upward and city rows downward, each into the 0.52
        # gap to the neighbouring pair (never the 0.14 within-pair gap). Multiple
        # callouts in one row stack at successive levels so they never overlap.
        direction = 1 if is_country else -1
        for level, (cx, txt) in enumerate(callouts):
            y_text = yy + direction * (bar_h / 2 + 0.13 + level * 0.17)
            ax.plot([cx, cx],
                    [yy + direction * bar_h / 2, y_text - direction * 0.03],
                    color="#9a9a9a", linewidth=0.7, zorder=1)
            ax.text(cx, y_text, txt, ha="center",
                    va="bottom" if direction > 0 else "top",
                    fontsize=label_fs, color="#1a1a1a", fontweight="bold",
                    zorder=3)

        social_pct = tiers["social_exclusive"]["pct"]
        ref_n = tiers["ta_ref_n"]
        ax.text(1.015, yy,
                f"unlisted: {social_pct:.1f} % (n = {social_n})",
                ha="left", va="center", fontsize=9, fontweight="bold", color="#1a1a1a")
        ax.text(-0.012, yy, f"ref n = {ref_n}",
                ha="right", va="center", fontsize=8.5, color="#1a1a1a")
        ax.text(-0.29, yy, DATASET_LABEL[key], ha="right", va="center",
                fontsize=12,
                fontweight="bold" if is_country else "normal",
                color="#1a1a1a")

    ax.set_xlim(0, 1)
    ax.set_xticks([0, 0.25, 0.5, 0.75, 1.0])
    ax.set_xticklabels(["0 %", "25 %", "50 %", "75 %", "100 %"])
    ax.set_xlabel("Share of strict-verified CTT destinations")
    ax.set_yticks([])
    # Extra headroom top and bottom so the outside callout labels are not clipped.
    ax.set_ylim(-0.72, max(yy for _, _, yy in rows) + 0.72)
    for spine in ("top", "right", "left"):
        ax.spines[spine].set_visible(False)

    ta_handles = [
        plt.Rectangle((0, 0), 1, 1, color=_lighten("#a0a0a0", tier_shades["mainstream"])),
        plt.Rectangle((0, 0), 1, 1, color=_lighten("#a0a0a0", tier_shades["niche"])),
        plt.Rectangle((0, 0), 1, 1, color=_lighten("#a0a0a0", tier_shades["social_exclusive"])),
    ]
    ta_labels = ["mainstream (TA top-60)", "niche (matched beyond rank 60)",
                 "unlisted (no match in TA reference)"]
    ax.legend(ta_handles, ta_labels, loc="upper center",
              bbox_to_anchor=(0.5, -0.12),
              title="TripAdvisor reference", title_fontsize=9.5,
              ncol=3, frameon=False, fontsize=9, alignment="left")

    fig.tight_layout()
    out_path = OUT_DIR / "corpus_fig_eq2_hero.png"
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved {out_path}")


def _ta_block(stats: dict, dataset: str) -> dict:
    if dataset in ("korea", "italy", "switzerland"):
        return stats["country_direct"][dataset]
    return stats[dataset]["ta_tiers"]


def fig_convergence_curve():
    """Unlisted share as the TA reference cutoff is relaxed."""
    stats = json.loads((Path(__file__).parent / "eval_stats.json").read_text())
    _, sanitized = load_sanitized_ta_ctt()
    datasets = ("korea", "italy", "switzerland", "seoul", "rome", "zurich")

    linestyles = {
        "korea": "-", "seoul": "-",
        "italy": "-", "rome": "-",
        "switzerland": "-", "zurich": "-",
    }

    fig, ax = plt.subplots(figsize=(8.2, 4.4))
    global_min_y = 100.0
    for dataset in datasets:
        block = _ta_block(stats, dataset)
        total = _destination_n(block, "ctt_destination_n", "ctt_destinations_n", "ctt_n")
        is_country = dataset in ("korea", "italy", "switzerland")
        # All six curves use the final primary reviewed match rows.
        ranks = sorted(
            int(rank)
            for row in sanitized.get(dataset, [])
            for rank in [row.get("ta_rank") or row.get("ranking")]
            if rank is not None
        )
        ref_n = int(block["ta_ref_n"])
        x_end = min(max(ref_n, max(ranks) if ranks else ref_n), 600)
        x = np.arange(1, x_end + 1)
        y = np.array([(total - sum(1 for rank in ranks if rank <= cutoff)) / total * 100
                      for cutoff in x])
        global_min_y = min(global_min_y, float(y.min()))
        ax.plot(
            x, y,
            color=COLORS[dataset],
            linestyle=linestyles[dataset],
            linewidth=2.4 if is_country else 1.5,
            alpha=0.95 if is_country else 0.75,
            label=COUNTRY_LABEL[dataset],
        )

    ax.axvline(60, color="#444444", linestyle=":", linewidth=1.2)
    ax.text(64, 96, "rank 60 mainstream cutoff", fontsize=8.5, color="#444444",
            va="top")
    ax.set_xlim(1, 620)
    ax.set_ylim(int(global_min_y // 10) * 10, 100)
    ax.set_xlabel("TripAdvisor rank cutoff")
    ax.set_ylabel("CTT destinations outside cutoff (%)")
    ax.grid(alpha=0.25, axis="y")
    ax.legend(ncol=2, frameon=False, fontsize=9, loc="upper right")
    fig.tight_layout()
    out_path = OUT_DIR / "corpus_fig_convergence_curve.png"
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved {out_path}")


def _find_match(rows: list[dict], needle: str) -> dict | None:
    needle = needle.lower()
    for row in rows:
        haystack = f"{row.get('ctt_name', '')} {row.get('ta_name', '')}".lower()
        if needle in haystack:
            return row
    return None


def fig_rank_vs_mentions():
    """TA national rank vs CTT mention count for confirmed matched rows."""
    stats = json.loads((Path(__file__).parent / "eval_stats.json").read_text())
    _, matches = load_sanitized_ta_ctt()
    rvm = stats.get("rank_vs_mentions", {})
    countries = ("korea", "italy", "switzerland")

    fig, axes = plt.subplots(1, 3, figsize=(10.2, 3.6), sharey=True)
    for ax, dataset in zip(axes, countries):
        rows = [
            r for r in matches.get(dataset, [])
            if r.get("ta_rank") or r.get("ranking")
        ]
        ranks = np.array([int(row.get("ta_rank") or row.get("ranking")) for row in rows])
        mentions = np.array([float(row.get("ctt_mention_count", 1)) for row in rows])
        ax.scatter(ranks, mentions, color=COLORS[dataset], alpha=0.42,
                   s=24, edgecolors="none")

        # Generated correlation annotation (descriptive only, no significance test).
        # Spearman rank correlation: ordinal rank axis + skewed mention counts.
        stat = rvm.get(dataset, {})
        if stat:
            ax.text(0.96, 0.94, f"n = {stat['matched_n']}\nρ = {stat['spearman_r']:+.2f}",
                    transform=ax.transAxes, ha="right", va="top", fontsize=9,
                    color="#1a1a1a",
                    bbox=dict(boxstyle="round,pad=0.3", fc="white", ec="#cccccc", alpha=0.85))

        ax.set_title(COUNTRY_LABEL[dataset], fontsize=11, fontweight="bold")
        ax.set_xlabel("TA national rank")
        ax.set_xlim(0, int(ranks.max()) + 10 if len(ranks) else 205)
        ax.set_yscale("log")
        ax.set_ylim(0.8, 35)
        ax.grid(alpha=0.25, which="both", axis="y")

    axes[0].set_ylabel("CTT video mentions (log scale)")
    fig.tight_layout()
    out_path = OUT_DIR / "corpus_fig_rank_vs_mentions.png"
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved {out_path}")


if __name__ == "__main__":
    main()
    with (DATA_DIR / "corpus_summary.json").open() as fh:
        corpus = json.load(fh)
    fig_funnel(corpus)
    fig_eq2_hero()
    fig_convergence_curve()
    fig_rank_vs_mentions()
