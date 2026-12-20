"""PRISMA 2020 flow diagram, all counts read from the data."""
from .. import prisma_flow as prisma

CAPTION = ""


def run(ctx) -> list[str]:
    c = prisma.prisma()
    return [f"PRISMA figure: {c['identified']:,} -> {c['included']:,} -> results/fig_prisma.svg"
            + ("" if not c["problems"] else " WARNING: " + "; ".join(c["problems"]))]
