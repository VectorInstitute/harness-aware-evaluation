"""Figs A-D placed on one page (a | d, then b, then c), no re-layout. Skipped if one of them was not drawn."""
from ..evidence import OUT

CAPTION = ""


def run(ctx) -> list[str]:
    names = {"a": "fig_A_overview", "b": "fig_B_evidence_map", "c": "fig_C_effects", "d": "fig_D_cost"}
    if not all((OUT / f"{v}.png").exists() for v in names.values()):
        return []
    # combined: the finished figures placed on one page (a | d, then b, then c), no re-layout
    from PIL import Image
    im = {k: Image.open(OUT / f"{v}.png").convert("RGB") for k, v in names.items()}
    L, pad = 70, 50                                          # left margin for the panel letters, gap between rows
    top_h = max(im["a"].height, im["d"].height)
    W = L + max(im["a"].width + pad + im["d"].width, im["b"].width, im["c"].width)
    H = top_h + im["b"].height + im["c"].height + 2 * pad
    page = Image.new("RGB", (W, H), "white")
    pos = {"a": (L, 0), "d": (L + im["a"].width + pad, 0), "b": (L, top_h + pad), "c": (L, top_h + im["b"].height + 2 * pad)}
    for k, xy in pos.items():
        page.paste(im[k], xy)
    from PIL import ImageDraw, ImageFont
    fnt = None
    for f in ("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf", "/System/Library/Fonts/Helvetica.ttc", "/Library/Fonts/Arial Bold.ttf"):
        try:
            fnt = ImageFont.truetype(f, 46); break
        except OSError:
            pass
    fnt = fnt or ImageFont.load_default()
    dr = ImageDraw.Draw(page)
    for k, (x, y) in pos.items():
        dr.text((x - L + 8 if k != "d" else x - 52, y + 4), k, fill="black", font=fnt)
    page.save(OUT / "fig_combined_results.png", dpi=(300, 300)); page.save(OUT / "fig_combined_results.pdf", resolution=300)

    return []
