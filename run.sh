#!/bin/bash
# Stage 1 in one go: database searches, imports of the manual exports (exports/<source>/), enrichment, query filter, dedupe.
# Run:  bash run.sh
# Safe to run again: finished steps are skipped; arXiv and OpenAlex continue where they stopped.
set -e
cd "$(dirname "$0")"
[ -f .env ] && { set -a; . ./.env; set +a; }     # API keys and SLR_DATA in .env (git-ignored)
D=${SLR_DATA:-data}
step() { echo; echo "=== $1 ==="; }
have() { ls "$D"/01_collection/runs/"$1"_*.csv >/dev/null 2>&1; }

if [ -z "$OPENALEX_API_KEY" ]; then
  echo "OPENALEX_API_KEY is not set in this terminal (add 'export OPENALEX_API_KEY=...' to ~/.zshrc, open a new terminal)."
  exit 1
fi

step "1 Collection: arXiv (searches the downloaded arXiv metadata, then adds the days after it; about 10 minutes)"
have arxiv && echo "already done, skipped" || python3 -m slr search arxiv

step "1 Collection: OpenReview"
if have openreview; then
  echo "already done, skipped"
else
  if [ -z "$OPENREVIEW_USERNAME" ]; then read -rp "OpenReview email: " OPENREVIEW_USERNAME; export OPENREVIEW_USERNAME; fi
  if [ -z "$OPENREVIEW_PASSWORD" ]; then read -rsp "OpenReview password (hidden): " OPENREVIEW_PASSWORD; echo; export OPENREVIEW_PASSWORD; fi
  echo ">>> ACTION NEEDED: OpenReview emails you a code. Type it below when asked."
  python3 -m slr search openreview
fi

step "1 Collection: ACL Anthology (downloads the full anthology with abstracts, then filters locally)"
have acl && echo "already done, skipped" || python3 -m slr search acl

step "1 Collection: OpenAlex (resumes if the daily budget ran out earlier)"
have openalex && echo "already done, skipped" || python3 -m slr search openalex

for src in scopus ieee_xplore acm_dl; do                 # manual sources: files saved by hand in exports/<source>/
  step "1 Collection: $src (manual export, see exports/$src/SEARCH.md)"
  if have "$src"; then echo "already done, skipped"
  elif ls exports/"$src"/*.{ris,csv,bib} >/dev/null 2>&1; then python3 -m slr import "$src"
  else echo "skipped: no files in exports/$src/ (run 'python3 -m slr strings' and follow exports/$src/SEARCH.md)"; fi
done

step "2 Enrichment: fill missing abstracts and years (arXiv, Crossref, Semantic Scholar; free)"
python3 -m slr enrich --free-only

step "3 Query filter"
python3 -m slr filter

if [ -f protocol/recall_set.csv ]; then                  # optional validation: known papers the search should find
  step "3 Query filter: recall on known papers (development set)"
  python3 -m slr recall --stage dev
fi

step "4 Dedupe + automatic exclusions A1-A3"
python3 -m slr dedupe

echo
echo "Stages 1-4 done. Next: stage 5, title/abstract screening (see README). Check: python3 -m slr status"
