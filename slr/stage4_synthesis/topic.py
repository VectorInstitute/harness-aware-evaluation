"""The review's topic, read from protocol/topic.yaml (research questions, harness components and colours, reference
rows, success metrics, category labels, domains) and protocol/prompts/domains.md. Nothing topic-specific is written
here: for a review on another topic, edit those two files.
"""
import re

import yaml

from ..core import CONFIG, PROMPTS

T = yaml.safe_load((CONFIG / "topic.yaml").read_text(encoding="utf-8"))

RQS = T["research_questions"]                       # {RQ: {question, analyses}}
ALWAYS = T.get("always", [])                         # analyses run whatever the RQs are

# RQ2/RQ3: rows of Fig. C, Table B and Fig. D
PARTS = [c["name"] for c in T["components"]]
PART_COL = {c["name"]: c["colour"] for c in T["components"]}
REFS = T["reference_rows"]                       # factor -> row name, for comparisons that change the model etc.
ORIENT = set(T["oriented_rows"])
SUCC = re.compile(T["success_metric"]["is"], re.I)
NOT_SUCC = re.compile(T["success_metric"]["is_not"], re.I)

# RQ1: Table A and Fig. E
GLOSS = {k: v["gloss"] for k, v in T["categories"].items()}
SHORT = {k: v["short"] for k, v in T["categories"].items()}
GROUPS = [(g["name"], set(g["codes"])) for g in T["screening_groups"]]

# RQ1: domains for Figs A and B
DOMAIN_LIST = T["domains"]["list"]
OTHER_DOMAIN = T["domains"]["other"]
DOMAINS = [(d["name"], d["regex"]) for d in T["domains"]["fallback"]]
DOMAIN_PROMPT = (PROMPTS / "domains.md").read_text(encoding="utf-8").rstrip("\n").replace("{domains}", "; ".join(DOMAIN_LIST))
