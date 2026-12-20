"""Pipeline figure: every step of the review with its numbers."""
from .. import pipeline_figure as pipeline

CAPTION = ""


def run(ctx) -> list[str]:
    return [pipeline.figure(ctx.plt)]
