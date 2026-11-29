"""Monthly chart records and drilldowns, calculated entirely during the build."""
from datetime import date
import re

TOP = 20
COMEBACK_GAP = 3
RESURRECTION_GAP = 6
PERENNIAL_MONTHS = 3


def month_number(value):
    return int(value[:4]) * 12 + int(value[5:7]) - 1


def month_label(number):
    return date(number // 12, number % 12 + 1, 1).strftime("%B %Y")


def pct(value, total):
    return round(100 * value / total, 4) if total else None


def album_label(row):
    return f"{row['artist']} — {row['name']}"


def board(title, description, rows, *columns):
    return {"title": title, "description": description, "rows": rows,
            "columns": [{"key": k, "label": label, "format": fmt} for k, label, fmt in columns]}


ALBUM = ("album", "Album", "text")
PLAYS = ("listens", "Plays", "number")
MINUTES = ("minutes", "Minutes", "number")
MONTH = ("month", "Month", "text")


def enrich_history(periods):
    months = [p for p in periods if p["kind"] == "month"]
    months.sort(key=lambda p: p["start"])
    numbers = [month_number(p["id"]) for p in months]
    available = set(numbers)
    lookup = {month_number(p["id"]): p for p in months}
    annuals = [p for p in periods if p["kind"] == "year"]
    coverage = {"months": len(months), "start": months[0]["id"] if months else None,
                "end": months[-1]["id"] if months else None,
                "missing": [month_label(n) for n in range(numbers[0], numbers[-1] + 1) if n not in available] if numbers else []}
    result = {"version": 1, "coverage": coverage, "definitions": {
        "chart_limit": TOP, "comeback_gap": COMEBACK_GAP, "resurrection_gap": RESURRECTION_GAP,
        "perennial_months": PERENNIAL_MONTHS,
        "note": "Records use available monthly reports and ordinal ranks with the existing title/artist tie-break. Annual rankings are excluded. Missing months break confirmed streaks and cannot prove an absence. All-time means available monthly history.",
        "repeat_rate": "Plays after each album's first play in the selected month / total album plays.",
        "first_seen": "First observed in available logs; an earlier annual report also establishes that an album was previously played. Missing logs can hide earlier plays."}, "by_metric": {}}
    for metric in ("listens", "seconds"):
        states, seen, last_played, last_top10 = {}, set(), {}, {}
        comebacks, resurrections, domination = [], [], []
        by_month = {}
        basis = "listening time" if metric == "seconds" else "album plays"
        for period in months:
            n = month_number(period["id"])
            rows = period["rankings"]["albums"][metric]
            current = {r["id"]: r for r in rows}
            previous_period = lookup.get(n - 1)
            previous = {r["id"]: r for r in previous_period["rankings"]["albums"][metric]} if previous_period else None
            known_before = set(seen)
            for annual in annuals:
                if annual["end"] < period["start"]:
                    known_before.update(r["id"] for r in annual["rankings"]["albums"][metric])
            fresh = [r for r in rows if r["id"] not in known_before]
            retained = [r for r in rows if previous is not None and r["id"] in previous]
            turnover = [r for r in rows if previous is not None and r["id"] not in previous]
            total_plays, total_time = period["summary"]["listens"], period["summary"]["seconds"]
            metrics, boards, album_history = [], {}, {}
            def add(key, label, value, unit, description, ranking):
                metrics.append({"id": key, "label": label, "value": value, "unit": unit, "description": description})
                boards[key] = ranking
            def simple(r):
                return {"album": album_label(r), "listens": r["listens"], "minutes": r["minutes"], "rank": r["rank"], "seconds": r["seconds"]}
            add("turnover", "Catalogue turnover", pct(len(turnover), len(rows)) if previous is not None else None, "%",
                "Share of this month's distinct albums absent from the preceding calendar month's report.",
                board("Catalogue turnover", "Albums absent from the previous month's listening. A missing previous report makes the rate unavailable." if previous is None else f"{len(turnover)} of {len(rows)} albums were absent from {previous_period['label']}.", [simple(r) for r in turnover], ALBUM, PLAYS, MINUTES))
            repeat_rows = [dict(simple(r), repeats=r["listens"] - 1) for r in rows if r["listens"] > 1]
            repeat_rows.sort(key=lambda r: (-r["repeats"], r["album"].casefold()))
            add("repeat", "Repeat rate", pct(total_plays - len(rows), total_plays), "%", result["definitions"]["repeat_rate"],
                board("Repeat listening", result["definitions"]["repeat_rate"], repeat_rows, ALBUM, ("repeats", "Repeat plays", "number"), PLAYS, MINUTES))
            share_key = "time_share" if metric == "seconds" else "listen_share"
            rotation = rows[:10]
            add("rotation", "Top 10 concentration", pct(sum(r[metric] for r in rotation), sum(r[metric] for r in rows)), "%",
                f"Share of this month's {basis} accounted for by its Top 10 albums.",
                board("Rotation concentration", f"Top 10 albums ranked by {basis}; percentages use the entire month's listening.", [dict(simple(r), share=r[share_key]) for r in rotation], ALBUM, ("share", "Month share", "percent"), PLAYS, MINUTES))
            dated = []
            for r in rows:
                match = re.match(r"^(\d{4})(?:$|[-/])", r.get("year", ""))
                if match and 1000 <= int(match[1]) <= 2999:
                    dated.append(dict(simple(r), year=int(match[1])))
            for key, label, reverse in (("oldest", "Oldest album", False), ("newest", "Newest album", True)):
                dated_order = sorted(dated, key=lambda r: (-r["year"] if reverse else r["year"], r["album"].casefold()))
                add(key, label, dated_order[0]["year"] if dated_order else None, "year",
                    dated_order[0]["album"] if dated_order else "No release years available.",
                    board(label + "s", f"Release years for {len(dated)} of {len(rows)} albums. Untagged years are excluded; equal years are tied.", dated_order, ALBUM, ("year", "Release year", "year"), PLAYS, MINUTES))
            add("new_entries", "New-entry share", pct(sum(r["listens"] for r in fresh), total_plays), "%", result["definitions"]["first_seen"],
                board("New entries", result["definitions"]["first_seen"], [simple(r) for r in fresh], ALBUM, PLAYS, MINUTES))
            previous_rows = []
            if previous is not None:
                for aid, old in previous.items():
                    previous_rows.append({"album": album_label(old), "status": "Retained" if aid in current else "Not played", "listens": current[aid]["listens"] if aid in current else 0})
                previous_rows.sort(key=lambda r: (r["status"] != "Retained", r["album"].casefold()))
            add("retention", "Retention rate", pct(len(retained), len(previous)) if previous is not None else None, "%",
                "Share of the preceding calendar month's distinct albums played again this month.",
                board("Album retention", "No previous calendar-month report is available." if previous is None else f"{len(retained)} of {len(previous)} albums from {previous_period['label']} returned.", previous_rows, ALBUM, ("status", "This month", "text"), PLAYS))
            winner = rows[0] if rows else None
            dominance = pct(winner[metric], sum(r[metric] for r in rows)) if winner else None
            add("domination", "No. 1 domination", dominance, "%", album_label(winner) if winner else "No listening recorded.",
                board("Chart domination", f"Share of the month's {basis} occupied by each ranked album.", [dict(simple(r), share=r[share_key]) for r in rows], ALBUM, ("rank", "Rank", "number"), ("share", "Month share", "percent"), PLAYS, MINUTES))
            if winner:
                domination.append(dict(simple(winner), month=period["label"], share=dominance))
            month_comebacks, month_resurrections = [], []
            for r in rows:
                aid = r["id"]
                state = states.setdefault(aid, {"album": album_label(r), "artist": r["artist"], "id": aid, "months": 0, "top10": 0, "number_ones": 0, "best_rank": r["rank"], "longest_run": 0, "longest_no1": 0, "run": 0, "no1_run": 0, "last_chart": None, "last_no1": None, "threshold_last": {}, "threshold_run": {}, "threshold_lower": {}, "total": 0, "first_appearance": period["label"], "max_monthly_listens": 0, "max_listens_month": ""})
                if r["listens"] > state["max_monthly_listens"]:
                    state["max_monthly_listens"] = r["listens"]
                    state["max_listens_month"] = period["label"]
                state["total"] += r[metric]
                state["best_rank"] = min(state["best_rank"], r["rank"])
                if r["rank"] <= TOP:
                    state["months"] += 1
                    state["run"] = state["run"] + 1 if state["last_chart"] == n - 1 else 1
                    state["longest_run"] = max(state["longest_run"], state["run"])
                    state["last_chart"] = n
                if r["rank"] == 1:
                    state["number_ones"] += 1
                    state["no1_run"] = state["no1_run"] + 1 if state["last_no1"] == n - 1 else 1
                    state["longest_no1"] = max(state["longest_no1"], state["no1_run"])
                    state["last_no1"] = n
                if r["rank"] <= 10:
                    state["top10"] += 1
                details = {}
                for threshold in (5, 10, 25):
                    last = state["threshold_last"].get(threshold)
                    qualifies = r["rank"] <= threshold
                    run = 0
                    lower = False
                    if qualifies:
                        run = state["threshold_run"].get(threshold, 0) + 1 if last == n - 1 else 1
                        lower = state["threshold_lower"].get(threshold, False) if last == n - 1 else n - 1 not in available
                    def appearance(index):
                        return {"month": month_label(index), "months_ago": n - index} if index is not None else None
                    details[str(threshold)] = {"streak": run, "streak_is_minimum": lower, "latest": appearance(n if qualifies else last), "previous": appearance(last)}
                    state["threshold_run"][threshold] = run
                    state["threshold_lower"][threshold] = lower
                    if qualifies:
                        state["threshold_last"][threshold] = n
                album_history[aid] = {"first_appearance": state["first_appearance"],
                                      "max_monthly_listens": state["max_monthly_listens"],
                                      "max_listens_month": state["max_listens_month"], **details}
                last = last_played.get(aid)
                gap = n - last - 1 if last is not None else 0
                if gap >= COMEBACK_GAP and all(k in available for k in range(last + 1, n)):
                    event = dict(simple(r), month=period["label"], away=gap, previous=month_label(last))
                    month_comebacks.append(event)
                    comebacks.append(event)
                if r["rank"] <= 10:
                    last = last_top10.get(aid)
                    gap = n - last - 1 if last is not None else 0
                    if gap >= RESURRECTION_GAP and all(k in available for k in range(last + 1, n)):
                        event = dict(simple(r), month=period["label"], away=gap, previous=month_label(last))
                        month_resurrections.append(event)
                        resurrections.append(event)
                    last_top10[aid] = n
                last_played[aid] = n
            seen.update(current)
            def return_board(title, events, gap, scope):
                return board(title, f"{scope} Returned after at least {gap} confirmed months away. Missing reports cannot establish an absence.", events, ALBUM, MONTH, ("away", "Months away", "number"), ("previous", "Previous appearance", "text"), ("rank", "Return rank", "number"), PLAYS, MINUTES)
            boards["comebacks"] = return_board("Comebacks · " + period["label"], month_comebacks, COMEBACK_GAP, "Away means absent from all listening. Ordered by current chart rank.")
            boards["resurrections"] = return_board("Resurrection chart · " + period["label"], month_resurrections, RESURRECTION_GAP, "Away means outside the Top 10. Ordered by current chart rank.")
            by_month[period["id"]] = {"metrics": metrics, "boards": boards, "album_history": album_history}
        def records(key, title, description, field, predicate=lambda r: True):
            rows = sorted((s for s in states.values() if predicate(s) and s[field] > 0), key=lambda s: (-s[field], -s["total"], s["album"].casefold()))
            return board(title, description, [{"album": s["album"], "value": s[field], "peak": s["best_rank"]} for s in rows], ALBUM, ("value", "Months", "number"), ("peak", "Peak rank", "number"))
        boards = {}
        boards["longevity"] = records("longevity", "Chart longevity", "Total months in the Top 20, including nonconsecutive appearances.", "months")
        boards["perennials"] = records("perennials", "The perennial favourites", "At least three Top 20 months, without ever reaching No. 1 in the available monthly reports.", "months", lambda s: s["months"] >= PERENNIAL_MONTHS and s["number_ones"] == 0)
        boards["number_ones"] = records("number_ones", "Most months at No. 1", "Total monthly No. 1 appearances, including nonconsecutive months.", "number_ones")
        boards["top10"] = records("top10", "Most Top 10 appearances", "Total monthly Top 10 appearances, including nonconsecutive months.", "top10")
        boards["chart_runs"] = records("chart_runs", "Longest uninterrupted chart run", "Most consecutive calendar months in the Top 20. Missing months break a confirmed run.", "longest_run")
        boards["no1_runs"] = records("no1_runs", "Longest No. 1 run", "Most consecutive calendar months at No. 1. Missing months break a confirmed run.", "longest_no1")
        by_artist = {}
        for s in states.values():
            if s["months"]:
                by_artist.setdefault(s["artist"].casefold(), []).append(s)
        single = [items[0] for items in by_artist.values() if len(items) == 1 and items[0]["artist"] != "Unknown"]
        single.sort(key=lambda s: (-s["months"], s["best_rank"], s["artist"].casefold()))
        boards["one_hit"] = board("One-hit wonders", "Artists with exactly one distinct album ever reaching the Top 20 in the available monthly reports. This describes this chart history, not the artist's career.", [{"artist": s["artist"], "album": s["album"], "months": s["months"], "peak": s["best_rank"]} for s in single], ("artist", "Artist", "text"), ALBUM, ("months", "Top 20 months", "number"), ("peak", "Peak rank", "number"))
        domination.sort(key=lambda r: (-(r["share"] or 0), r["month"], r["album"].casefold()))
        boards["domination"] = board("Chart domination records", f"Months ranked by the percentage of {basis} occupied by the No. 1 album.", domination, MONTH, ALBUM, ("share", "Month share", "percent"), PLAYS, MINUTES)
        comebacks.sort(key=lambda r: (-r[metric], -r["away"], r["album"].casefold()))
        resurrections.sort(key=lambda r: (r["rank"], -r["away"], r["album"].casefold()))
        boards["comebacks"] = board("Comeback history", "Albums returning after at least three confirmed months absent from listening; ranked by their return month's listening volume.", comebacks, ALBUM, MONTH, ("away", "Months away", "number"), PLAYS, MINUTES)
        boards["resurrections"] = board("The resurrection chart", "Albums returning to the Top 10 after at least six confirmed months outside it; ranked by return position, then time away.", resurrections, ALBUM, MONTH, ("away", "Months outside Top 10", "number"), ("rank", "Return rank", "number"), PLAYS, MINUTES)
        result["by_metric"][metric] = {"boards": boards, "by_month": by_month}
    return result
