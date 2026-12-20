# Contributing

Thanks for your interest. Issues and pull requests are welcome: bug reports, a source the search should cover, or
a port of the pipeline to another review topic.

To submit a PR, fill out the PR template. If it fixes an issue, link the issue.

## Setup

```bash
uv sync --all-extras --dev
uv run pre-commit install
```

## Before you push

```bash
uv run pytest tests                 # offline tests, no API calls
uv run pre-commit run --all-files   # lint (ruff), typos, whitespace, private-key check
uv run python -m slr results        # rebuilds results/ from data/: outputs should not change unless you meant them to
```

## Code style

- One file per pipeline step, read top to bottom. A short docstring at the top of each file says what goes in and
  what comes out.
- Paths come from `slr/core.py`, settings from `protocol/protocol.yaml`, research questions and topic-specific
  labels from `protocol/topic.yaml`. Nothing else is hard-coded.
- Names are lowercase full words (`deduplication.py`, not `dedupe.py`); the folder gives the context, and the
  number in a folder name is its run order.
- A new figure or table is one file in `slr/stage4_synthesis/analyses/` with `run(ctx)` and a `CAPTION`, listed
  under its RQ in `protocol/topic.yaml`.
- Ruff runs as a linter only (no auto-formatter), so the compact style stays: one idea per line, short helpers,
  comments that explain *why*.
- Never commit `.env`, PDFs, or the full working data.
