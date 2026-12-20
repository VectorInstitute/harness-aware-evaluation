"""Fig. B (RQ1): evidence map, harness components used and varied in each domain."""
from collections import Counter

from ..evidence import INK, LIGHT, PART_COL, PARTS, save

CAPTION = """**Figure B.** Evidence and gap map. Each circle gives the number of studies in a domain that use a harness part (at least one mechanism or result comparison coded to one of its subtopics, as in Table A); its shade gives the share of those studies that test the part experimentally. A dash marks a combination with no study."""


def draw(ctx):
    """Bubble size = studies using the component; solid wedge = share that vary it, light rest = kept fixed."""
    DOM, N, V, matplotlib, np, plt, short, studies = ctx.DOM, ctx.N, ctx.V, ctx.matplotlib, ctx.np, ctx.plt, ctx.short, ctx.studies
    from matplotlib.path import Path
    def pie(f):                                   # wedge marker from 12 o'clock, clockwise; max |vertex| = 1 so no rescaling
        t = np.linspace(np.pi / 2, np.pi / 2 - 2 * np.pi * f, max(3, int(80 * f)))
        v = [(0, 0)] + list(zip(np.cos(t), np.sin(t))) + [(0, 0)]
        return Path(v, [Path.MOVETO] + [Path.LINETO] * (len(v) - 2) + [Path.CLOSEPOLY])
    tint = lambda c, f: tuple(1 - (1 - x) * f for x in matplotlib.colors.to_rgb(c))
    size = lambda n: 40 + n * 4.6
    fig, ax = plt.subplots(figsize=(7.0, 3.5)); fig.subplots_adjust(left=.2, right=.87, top=.78, bottom=.03)
    for i, part in enumerate(PARTS):
        for j in range(len(DOM)):
            n, y = N[i, j], len(PARTS) - 1 - i
            if n == 0:
                ax.text(j, y, "–", ha="center", va="center", color="#b0b0b0", fontsize=7); continue
            c = PART_COL[part]
            ax.scatter(j, y, s=size(n), color=tint(c, .22), edgecolor=c, lw=.6, zorder=3)
            if V[i, j] >= .999:
                ax.scatter(j, y, s=size(n), color=c, lw=0, zorder=4)
            elif V[i, j] > 0:
                ax.scatter(j, y, s=size(n), marker=pie(V[i, j]), color=c, lw=0, zorder=4)
            ax.annotate(n, (j, y), xytext=(np.sqrt(size(n)) / 2 + 1.5, 0), textcoords="offset points", ha="left", va="center", fontsize=6, color=INK, zorder=5)
    kx = fig.add_axes([.885, .2, .11, .3]); kx.axis("off"); kx.set_xlim(0, 1); kx.set_ylim(-.2, 1.2)
    for f, lab in [(1, "all vary it"), (.5, "half vary it"), (0, "none vary it")]:
        kx.scatter(.14, f, s=90, color=tint("#555555", .22), edgecolor="#555555", lw=.6)
        if f >= .999: kx.scatter(.14, f, s=90, color="#555555", lw=0)
        elif f > 0: kx.scatter(.14, f, s=90, marker=pie(f), color="#555555", lw=0)
        kx.text(.34, f, lab, va="center", fontsize=6.2)
    kx.text(0, 1.45, "Number = studies using\nthe component\nSolid = varied\nLight = kept fixed", fontsize=6.2, va="bottom", linespacing=1.2)
    tot = Counter(r["domain"] for r in studies)
    ax.set_xticks(range(len(DOM)), [f"{short.get(d, d)}\n({tot[d]})" for d in DOM], rotation=0, ha="center")
    ax.xaxis.tick_top(); ax.set_yticks(range(len(PARTS)), PARTS[::-1])
    ax.set_xlim(-.6, len(DOM) - .4); ax.set_ylim(-.6, len(PARTS) - .4); ax.tick_params(length=0)
    for sp in ax.spines.values(): sp.set_visible(False)
    for k in np.arange(-.5, len(DOM), 1): ax.axvline(k, color=LIGHT, lw=.5, zorder=0)
    for k in np.arange(-.5, len(PARTS), 1): ax.axhline(k, color=LIGHT, lw=.5, zorder=0)
    return fig


def run(ctx) -> list[str]:
    save(draw(ctx), "fig_B_evidence_map")
    return []
