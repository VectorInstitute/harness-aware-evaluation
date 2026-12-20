"""Corpus figures (the review itself, not an RQ): timeline, review stages by year, venue types, topic shift."""
from .. import corpus_figures as corpus
from ..evidence import INK, LIGHT, MID, PART_COL, PARTS

CAPTION = """**Corpus timeline.** Included studies (n = {n}) per quarter of first appearance (date of the earliest version in the merged search record), by study type as in Figure A. Studies without a month are left out of the bars (count in summary.md). The last quarter is partial: the search ended on 30 November 2026.

**Review stages by year.** Records screened, eligible, quality candidates and included, by publication year (log scale); numbers in review_stages_by_year.csv. Records dated outside 2023–2026 are not shown.

**Venue types.** Included studies per quarter by publication status: conference, journal or workshop paper (peer-reviewed in any merged record), or preprint only.

**Topic shift.** Share of included studies that test each harness part, for studies that appeared up to June 2026 (open circles) and from July 2026 on (filled); the number gives the change in percentage points. Harness parts from the subtopic coding, as in Figure B."""


def run(ctx) -> list[str]:
    return corpus.corpus(ctx.plt, ctx.np, PART_COL, PARTS, ctx.TYPES, ctx.types, INK, MID, LIGHT)
