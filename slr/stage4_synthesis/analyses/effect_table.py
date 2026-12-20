"""Table B (RQ2/RQ3): effect, model interaction and cost change per harness component."""
from .. import summary_tables as tables

CAPTION = ""


def run(ctx) -> list[str]:
    return [tables.table_B(), ctx.own_line]
