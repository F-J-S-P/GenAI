#!/usr/bin/env python3
"""Fetch the abstracts of the six chosen papers from the Europe PMC REST API.

Output (under data/):
  pair{N}_{a|b}.txt   plain-text abstract only (the text fed to the LLM)
  metadata.json       title/authors/year/DOI/PMID/PMCID for the gold labels
Re-running skips files that already exist; use --force to refresh.

Usage:  python src/fetch_abstracts.py [--force]
"""
import argparse
import html
import json
import re
import sys
import time
from pathlib import Path

import requests

API = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# (pair id, role) -> (PMID, distinctive title fragment used as a sanity check)
PAPERS = {
    ("pair1", "a"): ("14625373", "Ethanol enhances"),
    ("pair1", "b"): ("17521845", "contradictory results"),
    ("pair2", "a"): ("27144355", "NMDAR inhibition-independent"),
    ("pair2", "b"): ("29802366", "not essential"),
    ("pair3", "a"): ("30153752", "Opioid Receptor Antagonism"),
    ("pair3", "b"): ("40795937", "ketamine plus naltrexone"),
}


def clean_abstract(raw: str) -> str:
    """Europe PMC returns abstracts with light HTML (<h4>, <p>, <i>, <sub>...)."""
    text = re.sub(r"<h4>(.*?)</h4>", r"\n\1: ", raw, flags=re.S)  # structured headings
    text = re.sub(r"</p>|<br\s*/?>", "\n", text)
    text = re.sub(r"<[^>]+>", "", text)  # drop remaining tags
    text = html.unescape(text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text)
    return text.strip()


def fetch(pmid: str) -> dict:
    params = {
        "query": f"EXT_ID:{pmid} AND SRC:MED",
        "resultType": "core",  # 'core' includes the abstract; 'lite' does not
        "format": "json",
    }
    r = requests.get(API, params=params, timeout=30)
    r.raise_for_status()
    results = r.json().get("resultList", {}).get("result", [])
    if not results:
        raise RuntimeError(f"No Europe PMC record for PMID {pmid}")
    return results[0]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="re-download existing files")
    args = ap.parse_args()

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    meta_path = DATA_DIR / "metadata.json"
    metadata = json.loads(meta_path.read_text()) if meta_path.exists() else {}
    problems = []

    for (pair, role), (pmid, title_hint) in PAPERS.items():
        key = f"{pair}_{role}"
        out = DATA_DIR / f"{key}.txt"
        if out.exists() and key in metadata and not args.force:
            print(f"[skip] {key} already fetched")
            continue

        rec = fetch(pmid)
        title = rec.get("title", "").rstrip(".")
        abstract = clean_abstract(rec.get("abstractText", ""))

        if title_hint.lower() not in title.lower():
            problems.append(f"{key}: title '{title}' does not contain '{title_hint}'")
        if len(abstract) < 400:
            problems.append(f"{key}: abstract suspiciously short ({len(abstract)} chars)")

        out.write_text(abstract + "\n", encoding="utf-8")
        metadata[key] = {
            "pmid": pmid,
            "pmcid": rec.get("pmcid"),
            "doi": rec.get("doi"),
            "title": title,
            "authors": rec.get("authorString"),
            "journal": rec.get("journalTitle"),
            "year": rec.get("pubYear"),
            "abstract_chars": len(abstract),
        }
        print(f"[ok]   {key}: {rec.get('pubYear')} | {title[:70]} ({len(abstract)} chars)")
        time.sleep(0.3)  # be polite to the API

    meta_path.write_text(json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8")

    if problems:
        print("\nCheck these manually:", *problems, sep="\n  - ")
        return 1
    print(f"\nDone. Files are in {DATA_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
