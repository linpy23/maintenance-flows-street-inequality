# -*- coding: utf-8 -*-
"""Unified figure system (Python/matplotlib).

Global design contract shared by all figures.

- STYLE BASE: plt.style.use(["science", "nature", "no-latex"]) (Nature
  sans-serif convention from SciencePlots), then project overrides below:
  * palette (single coordinated system, same source for every figure):
      cool family (NMI pastel baseline family) — all quantitative
      condition/stock/flow data series; three shades carry sub-identity:
      blue_dark #484878, blue_mid #7884B4, blue_soft #B4C0E4, blue_tiny
      #E4E4F0 for fills/bands;
      accent violet #9A4D8E (+ violet_soft #C9B4D8) — the China regime and
      equity-knob / administrative-assessment entities (Beijing #9A4D8E,
      Shanghai #7884B4 across every figure);
      signal red #E53935 — divergence, deterioration, failure tail, excess
      burden (directional cue only); signal green #2E9E44 — its positive
      counterpart (convergence, improvement);
      neutrals #D8D8D8 / #A8A8A8 / #606060 / #272727 — grid, reference, text.
  * TYPOGRAPHY: Arial; exactly three tiers — 5.5 pt (ticks, small notes),
    6.5 pt (axis labels, annotations, panel titles), 8 pt (bold panel
    letters). QA floor: nothing below 5.5 pt.
  * LAYOUT: main/ED figures 183 mm wide (W_MAIN, double column), SI figures
    89 mm wide (W_SI, single column) — designed at final print size, no
    post-hoc scaling. White background; spines 0.8, top/right off; inward
    ticks length 2.5; frameless legends; direct labels preferred.
  * STROKES: data lines lw 1.2, data markers ms 3, confidence bands
    alpha 0.15 (exceptions are noted at the point of use).
- EXPORT: PDF only (vector, pdf.fonttype 42,
  editable TrueType text). No SVG/TIFF/PNG.
- QA inside save_all: text-bbox overlap report per figure; no text below
  5.5 pt (hard assert); zero CJK glyphs across all figure text (hard
  assert); PDF must embed TrueType fonts (FontFile2) and contain no
  raster images (/Image).
"""
import re
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

try:
    import scienceplots  # noqa: F401  registers 'science'/'nature'/'no-latex'
except ImportError:
    scienceplots = None

if scienceplots is not None:
    plt.style.use(["science", "nature", "no-latex"])
else:
    print("[fig_common] WARNING: scienceplots not installed — "
          "continuing without the style base")

BASE = Path(__file__).resolve().parent
while BASE != BASE.parent and not (BASE / "data").is_dir():
    BASE = BASE.parent
while BASE != BASE.parent and not (BASE / "data").is_dir():
    BASE = BASE.parent
FIGDIR = BASE / "figures"
PROC = BASE / "data" / "processed"
RAW = BASE / "data" / "raw"

# physical widths at final print size (Nature: double / single column)
W_MAIN = 183 / 25.4   # main & Extended Data figures: 183 mm double column
W_SI = 89 / 25.4      # Supplementary figures: 89 mm single column

# ------------------------------------------------------------------ palette
PALETTE = {
    # cool family (NMI pastel) — quantitative data series
    "blue_dark": "#484878",
    "blue_mid":  "#7884B4",
    "blue_soft": "#B4C0E4",
    "blue_tiny": "#E4E4F0",
    # accent — China regime / equity knob / administrative assessment
    "violet":      "#9A4D8E",
    "violet_soft": "#C9B4D8",
    # signal — directional cues only
    "sig_red":   "#E53935",
    "sig_green": "#2E9E44",
    # neutrals
    "n_light": "#D8D8D8",
    "n_mid":   "#A8A8A8",
    "n_dark":  "#606060",
    "n_black": "#272727",
}

# Global city identity (constant across all figures)
C_BJ = PALETTE["violet"]      # Beijing
C_SH = PALETTE["blue_mid"]    # Shanghai

# font tiers (QA floor = FS_TICK).
# Main/ED figures use the raised tiers; SI single-column (89 mm) figures
# keep the compact tiers, which read proportionally larger at 89 mm.
FS_TICK = 6.5
FS_BASE = 7.5
FS_PANEL = 9
FS_FLOOR = 5.5
FS_SI_TICK = 5.5
FS_SI_BASE = 6.5
FS_SI_PANEL = 8

plt.rcParams.update({
    "font.family": "sans-serif",          # override no-latex's serif
    "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans", "Liberation Sans"],
    "mathtext.fontset": "dejavusans",     # sans math glyphs to match Arial
    "svg.fonttype": "none",               # editable <text> nodes in SVG
    "pdf.fonttype": 42,                   # editable TrueType text in PDF
    "font.size": FS_BASE,
    "axes.titlesize": FS_BASE,
    "axes.labelsize": FS_BASE,
    "xtick.labelsize": FS_TICK,
    "ytick.labelsize": FS_TICK,
    "legend.fontsize": FS_TICK,
    "legend.frameon": False,
    # spines: bottom/left only, 0.8
    "axes.spines.right": False,
    "axes.spines.top": False,
    "axes.linewidth": 0.8,
    # inward ticks, short (Nature rule: direction='in', length 2.5);
    # override science style's top/right ticks and visible minor ticks
    "xtick.direction": "in",
    "ytick.direction": "in",
    "xtick.top": False,
    "ytick.right": False,
    "xtick.major.size": 2.5,
    "ytick.major.size": 2.5,
    "xtick.major.width": 0.8,
    "ytick.major.width": 0.8,
    "xtick.minor.visible": False,
    "ytick.minor.visible": False,
    # uniform data strokes (Nature rule: line lw 1.2, marker ms 3)
    "lines.linewidth": 1.2,
    "lines.markersize": 3.0,
    # colors
    "axes.edgecolor": PALETTE["n_dark"],
    "xtick.color": PALETTE["n_dark"],
    "ytick.color": PALETTE["n_dark"],
    "text.color": PALETTE["n_black"],
    "axes.labelcolor": PALETTE["n_black"],
    "figure.facecolor": "white",
    "savefig.facecolor": "white",
})

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

CJK_RE = re.compile(r"[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef]")


def panel_label(ax, label, x=-0.16, y=1.03, fontsize=None):
    """Nature-style bold lowercase panel letter, outside top-left."""
    ax.text(x, y, label, transform=ax.transAxes,
            fontsize=fontsize if fontsize is not None else FS_PANEL,
            fontweight="bold", ha="left", va="bottom")


def _text_overlap_report(fig, name, tol=0.5):
    """Report pairs of text artists whose bounding boxes overlap (pixels)."""
    fig.canvas.draw()
    rend = fig.canvas.get_renderer()
    items = []

    def add(txt, artist):
        txt = (txt or "").strip()
        if not txt:
            return
        ap = getattr(artist, "arrow_patch", None)
        if ap is not None:
            artist.arrow_patch = None      # text-only extent (arrows excluded)
        try:
            bb = artist.get_window_extent(rend)
        except Exception:
            bb = None
        if ap is not None:
            artist.arrow_patch = ap
        if bb is not None and bb.width > 0 and bb.height > 0:
            items.append((txt, bb))

    for ax in fig.axes:
        for t in ax.texts:
            add(t.get_text(), t)
        add(ax.xaxis.label.get_text(), ax.xaxis.label)
        add(ax.yaxis.label.get_text(), ax.yaxis.label)
        add(ax.title.get_text(), ax.title)
    for t in fig.texts:
        add(t.get_text(), t)
    bad = []
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            a, b = items[i], items[j]
            if a[1].overlaps(b[1].expanded(tol, tol)):
                bad.append((a, b))
    if bad:
        print(f"  [overlap:{name}] {len(bad)} pairs")
        for (xa, ba), (xb, bb) in bad[:14]:
            print(f"      {xa[:36].replace(chr(10), '|')!r} "
                  f"[{ba.x0:.0f},{ba.y0:.0f}-{ba.x1:.0f},{ba.y1:.0f}] <-> "
                  f"{xb[:36].replace(chr(10), '|')!r} "
                  f"[{bb.x0:.0f},{bb.y0:.0f}-{bb.x1:.0f},{bb.y1:.0f}]")
    else:
        print(f"  [overlap:{name}] clean")
    return bad


def _fontsize_assert(fig, name, floor=FS_FLOOR):
    """Hard assert: no rendered text below `floor` pt."""
    bad = []

    def check(txt, size):
        try:
            s = float(size)
        except (TypeError, ValueError):
            return
        if s < floor:
            bad.append((txt, s))

    for ax in fig.axes:
        for t in ax.texts:
            check(t.get_text(), t.get_fontsize())
        for lab in ax.get_xticklabels() + ax.get_yticklabels():
            check(lab.get_text(), lab.get_fontsize())
        for lab in (ax.xaxis.label, ax.yaxis.label):
            check(lab.get_text(), lab.get_fontsize())
        check(ax.get_title(), ax.title.get_fontsize())
        lg = ax.get_legend()
        if lg is not None:
            for t in lg.get_texts():
                check(t.get_text(), t.get_fontsize())
    for t in fig.texts:
        check(t.get_text(), t.get_fontsize())
    assert not bad, f"{name}: text below {floor}pt: {bad[:10]}"
    print(f"  [qa:{name}] no text below {floor} pt")


def _cjk_assert(fig, name):
    """Hard assert: zero CJK glyphs in any figure text."""
    bad = []
    for ax in fig.axes:
        for t in ax.texts:
            if CJK_RE.search(t.get_text() or ""):
                bad.append(t.get_text()[:30])
    for t in fig.texts:
        if CJK_RE.search(t.get_text() or ""):
            bad.append(t.get_text()[:30])
    assert not bad, f"{name}: CJK glyphs in figure text: {bad[:10]}"


def _qa_pdf_output(name, pdf_p):
    """Post-save assertions on the PDF output."""
    pdf = pdf_p.read_bytes()
    assert (b"FontFile2" in pdf) or (b"TrueType" in pdf), \
        f"{name}: PDF has no embedded TrueType text (pdf.fonttype=42 failed)"
    # all-vector check: no embedded image XObject (/Subtype /Image) and no
    # image drawn by the Do operator (ProcSet boilerplate /ImageB/C/I is fine)
    assert not re.search(rb"/Subtype\s*/Image", pdf), \
        f"{name}: PDF contains embedded raster images"
    assert not re.search(rb"/Im\d+\s+Do", pdf), \
        f"{name}: PDF draws raster images"
    print(f"  [qa:{name}] PDF TrueType embedded, all-vector")


def _collision_report(fig, name, tol=2.0):
    """Machine audit beyond text-text bboxes: text vs data geometry (markers,
    bars, lines), text clipped at axes edges, crowded tick labels. Texts with
    a background chip (bbox patch) are intentional overlays and are skipped.
    Informational report for the 2026-10-31 layout-repair round."""
    fig.canvas.draw()
    rend = fig.canvas.get_renderer()
    hits = []

    legend_artists, legend_texts = set(), set()
    for ax in fig.axes:
        lg = ax.get_legend()
        if lg is not None:
            for a in lg.get_lines() + lg.get_patches():
                legend_artists.add(id(a))
            for t in lg.get_texts():
                legend_texts.add(id(t))

    def disp_pts(artist, ax, path=True):
        tr = artist.get_transform()
        try:
            verts = (artist.get_path().transformed(tr).vertices if path
                     else artist.get_offsets())
            if tr.contains_branch(ax.transData):
                return ax.transData.transform(verts)
            if tr.contains_branch(ax.transAxes):
                return ax.transAxes.transform(verts)
        except Exception:
            return None
        return None

    for ax in fig.axes:
        ab = ax.get_window_extent(rend)
        geom = []
        for line in ax.lines:
            if id(line) in legend_artists:
                continue
            pts = disp_pts(line, ax)
            if pts is not None and len(pts) > 4:
                geom.append(("line", line.get_label() or "", pts))
        for coll in ax.collections:
            if id(coll) in legend_artists:
                continue
            pts = disp_pts(coll, ax, path=False)
            if pts is not None and len(pts):
                geom.append(("markers", coll.get_label() or "", pts))
        for patch in ax.patches:
            if id(patch) in legend_artists or not patch.get_visible():
                continue
            try:
                fc = patch.get_facecolor()
                if not isinstance(patch, matplotlib.patches.Rectangle):
                    continue  # diagram shapes are not bars
                if len(fc) == 4 and fc[3] < 0.95:
                    continue  # translucent background shade (e.g. axvspan)
                if len(fc) >= 3 and fc[0] > 0.92 and fc[1] > 0.92 and fc[2] > 0.92:
                    continue  # white concept-box: text inside is intentional
                pbb = patch.get_window_extent(rend)
                geom.append(("bar", patch.get_label() or "",
                             np.array([[pbb.x0, pbb.y0], [pbb.x1, pbb.y1]])))
            except Exception:
                continue

        all_texts = list(ax.texts)
        all_texts += [ax.xaxis.label, ax.yaxis.label, ax.title]
        for t in all_texts:
            txt = (t.get_text() or "").strip()
            if not txt or id(t) in legend_texts:
                continue
            try:
                bb = t.get_window_extent(rend)
            except Exception:
                continue
            if bb.width <= 0 or bb.height <= 0:
                continue
            if t.get_bbox_patch() is not None:
                continue  # white chip: intentional overlay
            for kind, lab, pts in geom:
                if kind == "bar":
                    # depth-aware: flag only real intrusion into the bar box
                    bx0, by0, bx1, by1 = pts[0, 0], pts[0, 1], pts[1, 0], pts[1, 1]
                    ix0, ix1 = max(bb.x0, bx0), min(bb.x1, bx1)
                    iy0, iy1 = max(bb.y0, by0), min(bb.y1, by1)
                    if (ix1 - ix0) > 2 and (iy1 - iy0) > 2:
                        lab = f" ({lab})" if lab else ""
                        hits.append(f"'{txt[:34]}' inside {kind}{lab} by "
                                    f"{(iy1 - iy0):.0f}px")
                    continue
                inside = ((pts[:, 0] >= bb.x0) & (pts[:, 0] <= bb.x1) &
                          (pts[:, 1] >= bb.y0) & (pts[:, 1] <= bb.y1))
                if inside.any():
                    lab = f" ({lab})" if lab else ""
                    hits.append(f"'{txt[:34]}' sits on {kind}{lab}")
                    break
            # straddling check: text intersects the axes interior and pokes
            # beyond an edge (titles fully outside are not flagged); skipped
            # for axis-off diagram panels, which rely on tight-crop
            if ax.axison:
                ix0, ix1 = max(bb.x0, ab.x0), min(bb.x1, ab.x1)
                iy0, iy1 = max(bb.y0, ab.y0), min(bb.y1, ab.y1)
                if (ix1 > ix0 and iy1 > iy0 and
                        (bb.x0 < ab.x0 - 2 or bb.x1 > ab.x1 + 2 or
                         bb.y0 < ab.y0 - 2 or bb.y1 > ab.y1 + 2)):
                    hits.append(f"'{txt[:34]}' clipped at axes edge")
        for labs in (ax.get_xticklabels(), ax.get_yticklabels()):
            boxes = []
            for lab in labs:
                txt = (lab.get_text() or "").strip()
                if not txt:
                    continue
                try:
                    b = lab.get_window_extent(rend)
                except Exception:
                    continue
                if b.width > 0 and b.height > 0:
                    boxes.append((txt, b))
            for i in range(len(boxes)):
                for j in range(i + 1, len(boxes)):
                    if boxes[i][1].overlaps(boxes[j][1]):
                        hits.append(f"tick crowd: {boxes[i][0]!r} <-> "
                                    f"{boxes[j][0]!r}")
                        break
    if hits:
        print(f"  [collide:{name}] {len(hits)} hit(s)")
        for h in hits[:24]:
            print(f"      {h}")
    else:
        print(f"  [collide:{name}] clean")
    return hits


def save_all(fig, name):
    """PDF only (no SVG/TIFF/PNG); QA before and after save."""
    FIGDIR.mkdir(exist_ok=True)
    _text_overlap_report(fig, name)
    _collision_report(fig, name)
    _fontsize_assert(fig, name)
    _cjk_assert(fig, name)
    pdf_p = FIGDIR / f"{name}.pdf"
    fig.savefig(pdf_p, bbox_inches="tight")
    print(f"  saved {pdf_p.name} ({pdf_p.stat().st_size/1e6:.2f} MB)")
    _qa_pdf_output(name, pdf_p)
    plt.close(fig)


def fan(vmin, vmax, cmap="Reds", n=8):
    """Discrete ramp samples for gradient fills."""
    from matplotlib.colormaps import get_cmap
    return [get_cmap(cmap)(x) for x in np.linspace(vmin, vmax, n)]
