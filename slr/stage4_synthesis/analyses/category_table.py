"""Table A and Fig. E (RQ1): each codebook category with the studies that vary it; categories varied together; the BibTeX of the included studies."""
from .. import summary_tables as tables
from ..evidence import INK, MID, PART_COL

CAPTION = """**Figure E.** Harness subtopics tested together. Each node is a subtopic tested in at least 3 studies (size = number of studies; colour = harness part). A link joins two subtopics tested in the same study, drawn when at least 3 studies test both (width and opacity = number of such studies). Positions come from a force-directed layout in which subtopics often tested together pull each other closer (association strength, as in VOSviewer), so groups of nearby nodes are subtopics usually studied together. Links: fig_E_edges.csv."""


def run(ctx) -> list[str]:
    return tables.build(ctx.plt, ctx.np, PART_COL, INK, MID, ctx.halo)
