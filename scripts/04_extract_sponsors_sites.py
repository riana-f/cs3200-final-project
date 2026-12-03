"""Extract trial sponsor and facility data from ClinicalTrials.gov API v2.

Run from the repository root:
    python scripts/04_extract_sponsors_sites.py

Input:  data/processed/master_nct_ids.csv  (column: nct_id)
Outputs (all in data/processed):
    sponsor.csv, trial_sponsor.csv, site.csv, trial_site.csv,
    sponsor_site_fetch_status.csv

Requires Python 3.9+; uses only Python standard library.
Source: https://clinicaltrials.gov/api/v2/studies/{NCT_ID}
"""

import argparse
import csv
import json
import re
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

HEADERS = {"User-Agent": "CS3200-Alzheimers-Research/1.0 (academic data use)", "Accept": "application/json"}
NCT_PATTERN = re.compile(r"^NCT\d{8}$")


def clean(value, length=None):
    result = " ".join(str(value or "").split()).strip()
    return result[:length] if length else result


def write_csv(path, fields, rows):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(fields)
        for row in rows:
            writer.writerow([row.get(col, "") for col in fields])


def fetch_study(nct_id, cache_dir, max_attempts=4):
    cache_file = cache_dir / f"{nct_id}.json"
    if cache_file.exists():
        try:
            return json.loads(cache_file.read_text(encoding="utf-8")), "ok_cached"
        except (OSError, json.JSONDecodeError):
            cache_file.unlink(missing_ok=True)

    url = f"https://clinicaltrials.gov/api/v2/studies/{nct_id}"
    for attempt in range(max_attempts):
        request = Request(url, headers=HEADERS)
        try:
            with urlopen(request, timeout=30) as response:
                study = json.load(response)
            cache_file.write_text(json.dumps(study), encoding="utf-8")
            return study, "ok"
        except HTTPError as error:
            if error.code == 404:
                return None, "not_found"
            if error.code not in (429, 500, 502, 503, 504):
                return None, f"http_{error.code}"
            problem = f"http_{error.code}"
        except (URLError, TimeoutError, ValueError, OSError) as error:
            problem = type(error).__name__
        if attempt < max_attempts - 1:
            time.sleep(min(2 ** attempt, 8))
    return None, f"failed_{problem}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path("."), help="Path to repo root (default: current folder)")
    parser.add_argument("--limit", type=int, default=0, help="Optional smaller test, e.g. --limit 10")
    args = parser.parse_args()
    root = args.repo.resolve()
    processed = root / "data" / "processed"
    input_file = processed / "master_nct_ids.csv"
    if not input_file.is_file():
        sys.exit(f"Cannot find {input_file}. Run from repo root or use --repo PATH")

    with input_file.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or "nct_id" not in reader.fieldnames:
            sys.exit("Input CSV must contain a column named nct_id")
        ids = list(dict.fromkeys(clean(row.get("nct_id", "")).upper() for row in reader))
    bad = [nct for nct in ids if not NCT_PATTERN.fullmatch(nct)]
    if bad:
        sys.exit(f"Invalid NCT IDs: {bad[:10]}")
    if args.limit:
        ids = ids[: args.limit]
    print(f"Found {len(ids)} unique trial IDs", flush=True)

    cache = root / "data" / "raw" / "ctgov_sponsor_sites_cache"
    cache.mkdir(parents=True, exist_ok=True)
    processed.mkdir(parents=True, exist_ok=True)

    sponsor_ids = {}
    site_ids = {}
    sponsors = []
    trial_sponsors = []
    sites = []
    trial_sites = []
    status_rows = []
    seen_sponsor_links = set()
    seen_site_links = set()

    for ix, nct in enumerate(ids, 1):
        study, state = fetch_study(nct, cache)
        status_rows.append({"nct_id": nct, "fetch_status": state})
        if study is None:
            if ix % 100 == 0:
                print(f"Processed {ix}/{len(ids)}", flush=True)
            continue
        protocol = study.get("protocolSection") or {}
        sponsor_block = protocol.get("sponsorCollaboratorsModule") or {}
        sponsor_records = []
        lead = sponsor_block.get("leadSponsor") or {}
        if lead.get("name"):
            sponsor_records.append((lead, "LEAD"))
        for collaborator in sponsor_block.get("collaborators") or []:
            if collaborator.get("name"):
                sponsor_records.append((collaborator, "COLLABORATOR"))
        for record, role in sponsor_records:
            name = clean(record.get("name"), 255)
            category = clean(record.get("class"), 100)
            key = (name.casefold(), category.casefold())
            if key not in sponsor_ids:
                sponsor_ids[key] = len(sponsors) + 1
                sponsors.append({"sponsor_id": sponsor_ids[key], "sponsor_name": name, "agency_class": category})
            sponsor_id = sponsor_ids[key]
            link = (nct, sponsor_id, role)
            if link not in seen_sponsor_links:
                seen_sponsor_links.add(link)
                trial_sponsors.append({"trial_sponsor_id": len(trial_sponsors) + 1,
                                       "nct_id": nct, "sponsor_id": sponsor_id, "lead_or_collaborator": role})

        for location in (protocol.get("contactsLocationsModule") or {}).get("locations") or []:
            name = clean(location.get("facility"), 255)
            city = clean(location.get("city"), 100)
            state = clean(location.get("state"), 100)
            country = clean(location.get("country"), 100)
            if not any((name, city, state, country)):
                continue
            key = tuple(v.casefold() for v in (name, city, state, country))
            if key not in site_ids:
                site_ids[key] = len(sites) + 1
                sites.append({"site_id": site_ids[key], "site_name": name,
                              "city": city, "state": state, "country": country})
            site_id = site_ids[key]
            link = (nct, site_id)
            if link not in seen_site_links:
                seen_site_links.add(link)
                trial_sites.append({"trial_site_id": len(trial_sites) + 1,
                                    "nct_id": nct, "site_id": site_id})
        if ix % 100 == 0 or ix == len(ids):
            failures = sum(r["fetch_status"] not in ("ok", "ok_cached") for r in status_rows)
            print(f"Processed {ix}/{len(ids)}; unavailable or failed: {failures}", flush=True)
        # Avoid rapid-fire calls to the public API. Cached records skip the delay.
        if state == "ok":
            time.sleep(0.12)

    suffix = "_TEST" if args.limit else ""
    files = [
        (f"sponsor{suffix}.csv", ["sponsor_id", "sponsor_name", "agency_class"], sponsors),
        (f"trial_sponsor{suffix}.csv", ["trial_sponsor_id", "nct_id", "sponsor_id", "lead_or_collaborator"], trial_sponsors),
        (f"site{suffix}.csv", ["site_id", "site_name", "city", "state", "country"], sites),
        (f"trial_site{suffix}.csv", ["trial_site_id", "nct_id", "site_id"], trial_sites),
        (f"sponsor_site_fetch_status{suffix}.csv", ["nct_id", "fetch_status"], status_rows),
    ]
    for filename, cols, rows in files:
        path = processed / filename
        write_csv(path, cols, rows)
        print(f"Wrote {path.relative_to(root)}: {len(rows)} rows")
    failures = [r for r in status_rows if r["fetch_status"] not in ("ok", "ok_cached")]
    if failures:
        print(f"WARNING: {len(failures)} studies unavailable or failed; check sponsor_site_fetch_status{suffix}.csv")
    print("Source: ClinicalTrials.gov API v2; no AACT raw download required.")


if __name__ == "__main__":
    main()
