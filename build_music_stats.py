#!/usr/bin/env python3
"""Build static music-chart data. Python 3.9+, standard library only."""
from __future__ import annotations

import argparse
from calendar import monthrange
from datetime import date, datetime, timezone
import json
import math
import os
from pathlib import Path
import re
import sys
import tempfile
import unicodedata
from urllib.parse import quote
from chart_history import enrich_history

UNKNOWN = "Unknown"
MONTH_FILE = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])(?:-[^.]+)?\.json$", re.IGNORECASE)
YEAR_FILE = re.compile(r"^(\d{4})(?:-(?:12|13))?-all\.json$", re.IGNORECASE)


def text(value):
    return " ".join(unicodedata.normalize("NFC", str(value or "")).split())


def album_id(artist, name):
    return json.dumps([text(artist).casefold(), text(name).casefold()], ensure_ascii=False, separators=(",", ":"))


def number(value, field):
    if isinstance(value, bool):
        raise ValueError(f"{field}: expected a non-negative number")
    try:
        result = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{field}: expected a non-negative number") from None
    if not math.isfinite(result) or result < 0:
        raise ValueError(f"{field}: expected a finite non-negative number")
    return result


def genres(value):
    # Treat a string as one tag. List tags divide an album's weight equally.
    values = value if isinstance(value, list) else [value]
    unique = {}
    for item in values:
        label = text(item)
        if label:
            unique.setdefault(label.casefold(), label)
    return list(unique.values()) or [UNKNOWN]


def decade(value):
    match = re.match(r"^(\d{4})(?:$|[-/])", text(value))
    if not match or not 1000 <= int(match[1]) <= 2999:
        return UNKNOWN
    return f"{int(match[1]) // 10 * 10}s"


def artwork(artist, name, directory, url):
    # One local lookup during generation; no HEAD requests in the browser.
    stem = f"{artist} - {name}".lower()
    for extension in ("webp", "jpg", "jpeg", "png"):
        candidate = directory / f"{stem}.{extension}"
        if candidate.is_file() and candidate.resolve().is_relative_to(directory.resolve()):
            return url.rstrip("/") + "/" + quote(candidate.name)
    return url.rstrip("/") + "/cd_tray.jpg"


def read_period(path, art_dir, art_url):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    annual_name = YEAR_FILE.fullmatch(path.name)
    month_name = MONTH_FILE.fullmatch(path.name)
    if annual_name:
        year = int(annual_name[1])
        start, end = date(year, 1, 1), date(year, 12, 31)
        key, monthly = f"{year}-all", False
    elif month_name:
        year, month = int(month_name[1]), int(month_name[2])
        start = date(year, month, 1)
        end = date(year, month, monthrange(year, month)[1])
        key, monthly = start.strftime("%Y-%m"), True
    else:
        raise ValueError("expected YYYY-MM-XXX.json or an annual YYYY-12-all.json / YYYY-13-all.json / YYYY-all.json")
    raw_albums = data.get("albums")
    if not isinstance(raw_albums, dict):
        raise ValueError("albums must be an object")
    albums = []
    for raw in raw_albums.values():
        artist, name = text(raw.get("albumartist")) or UNKNOWN, text(raw.get("albumname"))
        if not name:
            raise ValueError("every album needs albumname")
        listens = number(raw.get("listencount"), f"{artist}/{name}: listencount")
        if not listens.is_integer():
            raise ValueError(f"{artist}/{name}: listencount must be an integer")
        seconds = number(raw.get("time"), f"{artist}/{name}: time")
        if not listens and seconds:
            raise ValueError(f"{artist}/{name}: positive time with zero listens")
        if not listens:
            continue
        albums.append({"id": album_id(artist, name), "artist": artist, "name": name,
                       "listens": int(listens), "seconds": seconds,
                       "genres": genres(raw.get("genre")), "decade": decade(raw.get("year")),
                       "year": text(raw.get("year")), "artwork": artwork(artist, name, art_dir, art_url)})
    return {"id": key, "kind": "month" if monthly else "year", "start": start.isoformat(),
            "end": end.isoformat(), "label": text(data.get("label")) or (start.strftime("%B %Y") if monthly else f"{start.year} — Whole year"),
            "description": text(data.get("description")), "source": path.name, "albums": albums}


def ranked(rows, metric):
    ordered = sorted(rows, key=lambda r: (-r[metric], r["name"].casefold(), r.get("artist", "").casefold()))
    return [dict(row, rank=i + 1) for i, row in enumerate(ordered)]


def decade_order(row):
    label = row.get("name", row.get("label", UNKNOWN))
    return (label == UNKNOWN, int(label[:4]) if label != UNKNOWN else 0)


def summarize(period):
    albums, artists, genre_rows, decade_rows = {}, {}, {}, {}
    for raw in period["albums"]:
        aid = raw["id"]
        if aid not in albums:
            albums[aid] = {k: raw[k] for k in ("id", "artist", "name", "year", "artwork")}
            albums[aid].update(listens=0, seconds=0)
        if not albums[aid]["year"] and raw["year"]:
            albums[aid]["year"] = raw["year"]
        albums[aid]["listens"] += raw["listens"]
        albums[aid]["seconds"] += raw["seconds"]
        for buckets, labels in ((artists, [raw["artist"]]), (genre_rows, raw["genres"]), (decade_rows, [raw["decade"]])):
            for label in labels:
                # Match casing/spacing while preserving the first display spelling.
                key = label.casefold()
                bucket = buckets.setdefault(key, {"id": key, "name": label, "listens": 0, "seconds": 0})
                bucket["listens"] += raw["listens"] / len(labels)
                bucket["seconds"] += raw["seconds"] / len(labels)
    total_listens = sum(row["listens"] for row in albums.values())
    total_seconds = sum(row["seconds"] for row in albums.values())
    all_rows = [*albums.values(), *artists.values(), *genre_rows.values(), *decade_rows.values()]
    for row in all_rows:
        row["minutes"] = round(row["seconds"] / 60, 2)
        row["listen_share"] = round(100 * row["listens"] / total_listens, 4) if total_listens else 0
        row["time_share"] = round(100 * row["seconds"] / total_seconds, 4) if total_seconds else 0
    result = {k: v for k, v in period.items() if k != "albums"}
    days = period.get("days_covered") or (date.fromisoformat(period["end"]) - date.fromisoformat(period["start"])).days + 1
    result["summary"] = {"listens": total_listens, "seconds": total_seconds, "minutes": math.floor(total_seconds / 60),
                         "unique_albums": len(albums), "unique_artists": len(artists),
                         "listens_per_day": round(total_listens / days, 2),
                         "average_album_minutes": round(total_seconds / total_listens / 60, 2) if total_listens else 0}
    result["rankings"] = {}
    result["leaders"] = {}
    for label, rows in (("albums", albums), ("artists", artists), ("genres", genre_rows), ("decades", decade_rows)):
        result["rankings"][label] = {metric: ranked(rows.values(), metric) for metric in ("listens", "seconds")}
        result["leaders"][label] = {}
        for metric in ("listens", "seconds"):
            known = [r for r in result["rankings"][label][metric] if r["name"] != UNKNOWN]
            result["leaders"][label][metric] = known[0] if known else None
    result["rankings"]["genres"]["alphabetical"] = sorted(genre_rows.values(), key=lambda r: r["name"].casefold())
    result["rankings"]["decades"]["chronological"] = sorted(decade_rows.values(), key=decade_order)
    return result


def make_trends(months):
    first, last = date.fromisoformat(months[0]["start"]), date.fromisoformat(months[-1]["start"])
    by_id = {p["id"]: p for p in months}
    axis = []
    current = first.replace(day=1)
    while current <= last:
        key = current.strftime("%Y-%m")
        axis.append({"id": key, "label": current.strftime("%b %Y"), "available": key in by_id})
        current = date(current.year + (current.month == 12), current.month % 12 + 1, 1)
    result = {"months": axis, "orders": {}}
    for category in ("albums", "artists", "genres", "decades"):
        catalog = {}
        lookup = {}
        for period in months:
            lookup[period["id"]] = {r["id"]: r for r in period["rankings"][category]["listens"]}
            for row in period["rankings"][category]["listens"]:
                entry = catalog.setdefault(row["id"], {"id": row["id"], "name": row["name"], "artist": row.get("artist", ""), "label": f'{row["artist"]} — {row["name"]}' if category == "albums" else row["name"], "total_listens": 0, "total_seconds": 0})
                entry["total_listens"] += row["listens"]
                entry["total_seconds"] += row["seconds"]
        entries = sorted(catalog.values(), key=lambda r: (-r["total_listens"], r["label"].casefold()))
        if category == "decades":
            entries.sort(key=decade_order)
        order_keys = {"listens": lambda r: (-r["total_listens"], r["label"].casefold()),
                      "seconds": lambda r: (-r["total_seconds"], r["label"].casefold()),
                      "name": lambda r: r["label"].casefold()}
        if category == "albums":
            order_keys.update(artist=lambda r: (r["artist"].casefold(), r["name"].casefold()),
                              album=lambda r: (r["name"].casefold(), r["artist"].casefold()))
        if category == "decades":
            order_keys = {"year": decade_order}
        result["orders"][category] = {name: [r["id"] for r in sorted(entries, key=key)] for name, key in order_keys.items()}
        for entry in entries:
            entry["values"] = {}
            for metric in ("listens", "minutes", "listen_share", "time_share"):
                entry["values"][metric] = [None if not m["available"] else lookup[m["id"]].get(entry["id"], {}).get(metric, 0) for m in axis]
        result[category] = entries
    return result


def compile_months(months, kind, key, start, end, label):
    count = len(months)
    description = "Compiled from " + str(count) + " monthly " + ("report" if count == 1 else "reports")
    if kind == "year" and count < 12:
        description += "; " + str(12 - count) + " months missing"
    source = key[:4] + "-13-all.json" if kind == "year" else "all-time.json"
    days = sum((date.fromisoformat(month["end"]) - date.fromisoformat(month["start"])).days + 1
               for month in months)
    return {"id": key, "kind": kind, "start": start, "end": end,
            "label": label, "description": description, "source": source, "days_covered": days,
            "albums": [album for month in months for album in month["albums"]]}


def compilation_json(period):
    albums = {}
    for raw in period["albums"]:
        key = raw["id"]
        if key not in albums:
            artist = "" if raw["artist"] == UNKNOWN else raw["artist"]
            albums[key] = {"albumname": raw["name"], "albumartist": artist,
                           "listencount": 0, "time": 0, "year": "", "genre": ""}
        album = albums[key]
        album["listencount"] += raw["listens"]
        album["time"] += raw["seconds"]
        if raw["year"]:
            album["year"] = raw["year"]
        if raw["genres"] != [UNKNOWN]:
            album["genre"] = raw["genres"][0] if len(raw["genres"]) == 1 else raw["genres"]

    named = {}
    for album in albums.values():
        artist = album["albumartist"]
        name = artist + "/" + album["albumname"] if artist else album["albumname"]
        named[name] = album
    return {"label": period["label"], "description": period["description"],
            "startdate": period["start"].replace("-", "/"),
            "enddate": period["end"].replace("-", "/"),
            "totaltime": sum(album["time"] for album in albums.values()), "albums": named}


def write_json(path, data, pretty=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as handle:
            temporary = Path(handle.name)
            json.dump(data, handle, ensure_ascii=False, indent=4 if pretty else None,
                      separators=None if pretty else (",", ":"), allow_nan=False)
            handle.write("\n")
        os.replace(temporary, path)
    finally:
        if temporary and temporary.exists():
            temporary.unlink()


def build(input_dir, output, art_dir, art_url):
    # Always build from monthly files. Old and newly generated annual files must
    # never be counted as extra listens on the next run.
    paths = sorted(p for p in input_dir.iterdir() if p.is_file() and MONTH_FILE.fullmatch(p.name)
                   and not YEAR_FILE.fullmatch(p.name) and p.resolve() != output.resolve())
    if not paths:
        raise ValueError(f"no monthly YYYY-MM[-name].json files found in {input_dir}")
    months, seen = [], set()
    for path in paths:
        try:
            period = read_period(path, art_dir, art_url)
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise ValueError(f"{path.name}: {exc}") from exc
        if period["id"] in seen:
            raise ValueError(f"duplicate period {period['id']}: {path.name}")
        seen.add(period["id"])
        months.append(period)
    months.sort(key=lambda p: p["start"])

    annuals = []
    for year in sorted({int(month["id"][:4]) for month in months}):
        group = [month for month in months if month["id"].startswith(str(year) + "-")]
        annuals.append(compile_months(group, "year", str(year) + "-all",
                                      f"{year}-01-01", f"{year}-12-31", f"{year} — Whole year"))
    all_time = compile_months(months, "all", "all-time", months[0]["start"],
                              months[-1]["end"], "All time")
    periods = [summarize(p) for p in months + annuals + [all_time]]
    periods.sort(key=lambda p: (p["start"], {"year": 0, "month": 1, "all": 2}[p["kind"]]))
    monthly_periods = [p for p in periods if p["kind"] == "month"]
    payload = {"schema_version": 1, "generated_at": datetime.now(timezone.utc).isoformat(),
               "methodology": {"default_metric": "seconds", "time_unit": "seconds", "unknown": UNKNOWN,
                               "shares": "Includes all listening, including Unknown. List genre tags split weight equally.",
                               "trends": "Monthly files only; missing calendar months are null, absent albums in available months are zero.",
                               "compilations": "Yearly and all-time figures are built from available monthly reports only."},
               "default_period": months[-1]["id"],
               "periods": periods, "trends": make_trends(monthly_periods)}
    payload["history"] = enrich_history(periods)
    for annual in annuals:
        write_json(input_dir / (annual["id"][:4] + "-13-all.json"), compilation_json(annual), pretty=True)
    write_json(input_dir / "all-time.json", compilation_json(all_time), pretty=True)
    write_json(output, payload)
    return payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=Path("assets/statfiles"))
    parser.add_argument("--output", type=Path, default=Path("assets/statfiles/music-stats.json"))
    parser.add_argument("--artwork-dir", type=Path, default=Path("assets/albumart"))
    parser.add_argument("--artwork-url", default="/assets/albumart")
    args = parser.parse_args()
    try:
        data = build(args.input_dir, args.output, args.artwork_dir, args.artwork_url)
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"Wrote {args.output}: {len(data['trends']['months'])} calendar months, "
          f"{sum(p['kind'] == 'year' for p in data['periods'])} yearly compilations, and all time.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
