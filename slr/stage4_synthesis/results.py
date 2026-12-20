"""Synthesis: every figure and table, driven by the research questions in protocol/topic.yaml.

    python -m slr results     (alias: reproduce)

Each RQ lists its analyses; each analysis is one file in analyses/ with a `run(ctx)` that writes its figures or tables
to results/ and returns lines for results/summary.md, and a CAPTION for results/captions.md. `ctx` is built once by
evidence.context() (the included studies and the checked extraction, already turned into effects and costs).
To add an RQ: write analyses/<name>.py on the pattern of an existing one and list <name> under the RQ in topic.yaml.
"""
from __future__ import annotations

import importlib

from ..core import Stop, log, rel, say
from .evidence import OUT, context
from .topic import ALWAYS, RQS


def analysis(name: str):
    try:
        return importlib.import_module(f".analyses.{name}", __package__)
    except ModuleNotFoundError as e:
        if e.name and e.name.endswith(f"analyses.{name}"):
            raise Stop(f"no analysis '{name}' in slr/stage4_synthesis/analyses/ (listed in protocol/topic.yaml)")
        raise


def results() -> None:
    plan = [(rq, name) for rq, v in RQS.items() for name in v["analyses"]] + [("always", name) for name in ALWAYS]
    mods = {name: analysis(name) for _, name in plan}            # fail on a typo before any work is done
    ctx = context()
    lines = ["# Results figures", "", f"Studies: {ctx.n}. Effect sizes from verified items (tables and text); "
             "'needs check', 'unusable' and figure readings left out."]
    done = set()
    for rq, name in plan:
        if name in done:
            continue
        done.add(name)
        lines += ["", f"## {rq}: {name}" if rq != "always" else f"## {name}"] + mods[name].run(ctx)
    caps = [mods[n].CAPTION for n in dict.fromkeys(n for _, n in plan) if mods[n].CAPTION]
    fields = {k: v for k, v in vars(ctx).items() if isinstance(v, (int, str))}
    (OUT / "captions.md").write_text("\n\n".join(["# Figure captions (drafts)"] + [c.format_map(fields) for c in caps]) + "\n",
                                     encoding="utf-8")
    (OUT / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    log("results_figures", studies=ctx.n, rows=len(ctx.rows), cost_points=ctx.npts, analyses=sorted(done))
    say("\n".join(lines)); say(f"figures -> {rel(OUT)}")
