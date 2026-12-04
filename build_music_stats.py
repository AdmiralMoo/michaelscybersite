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
UNKNOWN = 'Unknown'
MONTH_FILE = re.compile('^(\\d{4})-(0[1-9]|1[0-2])(?:-[^.]+)?\\.json$', re.IGNORECASE)
YEAR_FILE = re.compile('^(\\d{4})(?:-(?:12|13))?-all\\.json$', re.IGNORECASE)


def text(value):
    return ' '.join(unicodedata.normalize('NFC', str(value or '')).split())


def album_id(artist, name):
    return json.dumps(
        [text(artist).casefold(), text(name).casefold()],
        ensure_ascii=False,
        separators=(',', ':'),
    )


def number(value, field):
    if isinstance(value, bool):
        raise ValueError(f'{field}: expected a non-negative number')
    try:
        result = float(value)
    except (TypeError, ValueError):
        raise ValueError(f'{field}: expected a non-negative number') from None
    if not math.isfinite(result) or result < 0:
        raise ValueError(f'{field}: expected a finite non-negative number')
    return result


#Treat a string as one tag. List tags divide an album's weight equally.
def genres(value):
    if isinstance(value, list):
        values = value
    else:
        values = [value]
    unique = {}
    for item in values:
        label = text(item)
        if label:
            unique.setdefault(label.casefold(), label)
    return list(unique.values()) or [UNKNOWN]


def decade(value):
    match = re.match('^(\\d{4})(?:$|[-/])', text(value))
    if not match or not 1000 <= int(match[1]) <= 2999:
        return UNKNOWN
    return f'{int(match[1]) // 10 * 10}s'


#One local lookup during generation; no HEAD requests in the browser.
def artwork(artist, name, directory, url):
    stem = f'{artist} - {name}'.lower()
    for extension in ('webp', 'jpg', 'jpeg', 'png'):
        candidate = directory / f'{stem}.{extension}'
        if candidate.is_file() and candidate.resolve().is_relative_to(directory.resolve()):
            return url.rstrip('/') + '/' + quote(candidate.name)
    return url.rstrip('/') + '/cd_tray.jpg'


#Use the filename for the month and read the album counts inside the JSON.
def read_period(path, art_dir, art_url):
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    annual_name = YEAR_FILE.fullmatch(path.name)
    month_name = MONTH_FILE.fullmatch(path.name)
    if annual_name:
        year = int(annual_name[1])
        (start, end) = (date(year, 1, 1), date(year, 12, 31))
        (key, monthly) = (f'{year}-all', False)
    elif month_name:
        (year, month) = (int(month_name[1]), int(month_name[2]))
        start = date(year, month, 1)
        end = date(year, month, monthrange(year, month)[1])
        (key, monthly) = (start.strftime('%Y-%m'), True)
    else:
        raise ValueError(
            'expected YYYY-MM-XXX.json or an annual YYYY-12-all.json / YYYY-13-all.json / YYYY-all.json',
        )
    raw_albums = data.get('albums')
    if not isinstance(raw_albums, dict):
        raise ValueError('albums must be an object')
    albums = []
    for raw in raw_albums.values():
        (artist, name) = (text(raw.get('albumartist')) or UNKNOWN, text(raw.get('albumname')))
        if not name:
            raise ValueError('every album needs albumname')
        listens = number(raw.get('listencount'), f'{artist}/{name}: listencount')
        if not listens.is_integer():
            raise ValueError(f'{artist}/{name}: listencount must be an integer')
        seconds = number(raw.get('time'), f'{artist}/{name}: time')
        if not listens and seconds:
            raise ValueError(f'{artist}/{name}: positive time with zero listens')
        if not listens:
            continue
        albums.append(
            {
                'id': album_id(artist, name),
                'artist': artist,
                'name': name,
                'listens': int(listens),
                'seconds': seconds,
                'genres': genres(raw.get('genre')),
                'decade': decade(raw.get('year')),
                'year': text(raw.get('year')),
                'artwork': artwork(artist, name, art_dir, art_url),
            },
        )
    if monthly:
        kind_value = 'month'
    else:
        kind_value = 'year'
    report_label = text(data.get('label'))
    if not report_label:
        if monthly:
            report_label = start.strftime('%B %Y')
        else:
            report_label = f'{start.year} — Whole year'
    return {
        'id': key,
        'kind': kind_value,
        'start': start.isoformat(),
        'end': end.isoformat(),
        'label': report_label,
        'description': text(data.get('description')),
        'source': path.name,
        'albums': albums,
    }


def ranked(rows, metric):


    #Use these fields to order the entries.
    def get_name_sort_value(ranking_entry):
        return (-ranking_entry[metric], ranking_entry['name'].casefold(), ranking_entry.get('artist', '').casefold())
    ordered = sorted(rows, key=get_name_sort_value)
    ranked_rows = []
    for (listed_index, listed_row_3) in enumerate(ordered):
        ranked_rows.append(dict(listed_row_3, rank=listed_index + 1))
    return ranked_rows


def decade_order(row):
    label = row.get('name', row.get('label', UNKNOWN))
    if label != UNKNOWN:
        decade_year = int(label[:4])
    else:
        decade_year = 0
    return (label == UNKNOWN, decade_year)


#Add the album, artist, genre, and decade totals for one report.
#Match casing/spacing while preserving the first display spelling.
def summarize(period):
    (albums, artists, genre_rows, decade_rows) = ({}, {}, {}, {})
    for raw in period['albums']:
        album_identifier = raw['id']
        if album_identifier not in albums:
            album_details = {}
            for listed_dictionary_key_2 in ('id', 'artist', 'name', 'year', 'artwork'):
                album_details[listed_dictionary_key_2] = raw[listed_dictionary_key_2]
            albums[album_identifier] = album_details
            albums[album_identifier].update(listens=0, seconds=0)
        if not albums[album_identifier]['year'] and raw['year']:
            albums[album_identifier]['year'] = raw['year']
        albums[album_identifier]['listens'] += raw['listens']
        albums[album_identifier]['seconds'] += raw['seconds']
        #An album with several genres shares its listening equally among them.
        for (buckets, labels) in ((artists, [raw['artist']]), (genre_rows, raw['genres']), (decade_rows, [raw['decade']])):
            for label in labels:
                key = label.casefold()
                bucket = buckets.setdefault(key, {
                    'id': key,
                    'name': label,
                    'listens': 0,
                    'seconds': 0,
                })
                bucket['listens'] += raw['listens'] / len(labels)
                bucket['seconds'] += raw['seconds'] / len(labels)
    album_play_counts = []
    for listed_row in albums.values():
        album_play_counts.append(listed_row['listens'])
    total_listens = sum(album_play_counts)
    album_listening_times = []
    for listed_row_2 in albums.values():
        album_listening_times.append(listed_row_2['seconds'])
    total_seconds = sum(album_listening_times)
    all_rows = [*albums.values(), *artists.values(), *genre_rows.values(), *decade_rows.values()]
    for row in all_rows:
        row['minutes'] = round(row['seconds'] / 60, 2)
        if total_listens:
            row['listen_share'] = round(100 * row['listens'] / total_listens, 4)
        else:
            row['listen_share'] = 0
        if total_seconds:
            row['time_share'] = round(100 * row['seconds'] / total_seconds, 4)
        else:
            row['time_share'] = 0
    result = {}
    for (listed_dictionary_key, listed_v) in period.items():
        if listed_dictionary_key != 'albums':
            result[listed_dictionary_key] = listed_v
    days = period.get('days_covered') or (date.fromisoformat(period['end']) - date.fromisoformat(period['start'])).days + 1
    if total_listens:
        average_album_minutes_value = round(total_seconds / total_listens / 60, 2)
    else:
        average_album_minutes_value = 0
    result['summary'] = {
        'listens': total_listens,
        'seconds': total_seconds,
        'minutes': math.floor(total_seconds / 60),
        'unique_albums': len(albums),
        'unique_artists': len(artists),
        'listens_per_day': round(total_listens / days, 2),
        'average_album_minutes': average_album_minutes_value,
    }
    result['rankings'] = {}
    result['leaders'] = {}
    for (label, rows) in (('albums', albums), ('artists', artists), ('genres', genre_rows), ('decades', decade_rows)):
        category_rankings = {}
        for listed_metric in ('listens', 'seconds'):
            category_rankings[listed_metric] = ranked(rows.values(), listed_metric)
        result['rankings'][label] = category_rankings
        result['leaders'][label] = {}
        for metric in ('listens', 'seconds'):
            known = []
            for listed_ranking_entry in result['rankings'][label][metric]:
                if listed_ranking_entry['name'] != UNKNOWN:
                    known.append(listed_ranking_entry)
            if known:
                result['leaders'][label][metric] = known[0]
            else:
                result['leaders'][label][metric] = None


    def get_name_sort_value_2(ranking_entry):
        return ranking_entry['name'].casefold()
    result['rankings']['genres']['alphabetical'] = sorted(genre_rows.values(), key=get_name_sort_value_2)
    result['rankings']['decades']['chronological'] = sorted(decade_rows.values(), key=decade_order)
    return result


#Build one value for each month. None means that the monthly file is missing.
def make_trends(months):
    (first, last) = (date.fromisoformat(months[0]['start']), date.fromisoformat(months[-1]['start']))
    by_id = {}
    for listed_period_entry in months:
        by_id[listed_period_entry['id']] = listed_period_entry
    axis = []
    current = first.replace(day=1)
    while current <= last:
        key = current.strftime('%Y-%m')
        axis.append({
            'id': key,
            'label': current.strftime('%b %Y'),
            'available': key in by_id,
        })
        current = date(current.year + (current.month == 12), current.month % 12 + 1, 1)
    result = {
        'months': axis,
        'orders': {},
    }
    for category in ('albums', 'artists', 'genres', 'decades'):
        catalog = {}
        lookup = {}
        for period in months:
            monthly_album_lookup = {}
            for listed_ranking_entry_2 in period['rankings'][category]['listens']:
                monthly_album_lookup[listed_ranking_entry_2['id']] = listed_ranking_entry_2
            lookup[period['id']] = monthly_album_lookup
            for row in period['rankings'][category]['listens']:
                if category == 'albums':
                    label_value = f"{row['artist']} — {row['name']}"
                else:
                    label_value = row['name']
                entry = catalog.setdefault(
                    row['id'],
                    {
                        'id': row['id'],
                        'name': row['name'],
                        'artist': row.get('artist', ''),
                        'label': label_value,
                        'total_listens': 0,
                        'total_seconds': 0,
                    },
                )
                entry['total_listens'] += row['listens']
                entry['total_seconds'] += row['seconds']


        #Use these fields to order the entries.
        def get_total_listens_and_label_sort_value(ranking_entry):
            return (-ranking_entry['total_listens'], ranking_entry['label'].casefold())
        entries = sorted(catalog.values(), key=get_total_listens_and_label_sort_value)
        if category == 'decades':
            entries.sort(key=decade_order)


        def get_total_listens_and_label_sort_value_2(ranking_entry):
            return (-ranking_entry['total_listens'], ranking_entry['label'].casefold())


        #Use these fields to order the entries.
        def get_total_seconds_and_label_sort_value(ranking_entry):
            return (-ranking_entry['total_seconds'], ranking_entry['label'].casefold())


        #Use these fields to order the entries.
        def get_label_sort_value(ranking_entry):
            return ranking_entry['label'].casefold()
        order_keys = {
            'listens': get_total_listens_and_label_sort_value_2,
            'seconds': get_total_seconds_and_label_sort_value,
            'name': get_label_sort_value,
        }
        if category == 'albums':


            #Use these fields to order the entries.
            def get_artist_and_name_sort_value(ranking_entry):
                return (ranking_entry['artist'].casefold(), ranking_entry['name'].casefold())


            #Use these fields to order the entries.
            def get_name_and_artist_sort_value(ranking_entry):
                return (ranking_entry['name'].casefold(), ranking_entry['artist'].casefold())
            order_keys.update(
                artist=get_artist_and_name_sort_value,
                album=get_name_and_artist_sort_value,
            )
        if category == 'decades':
            order_keys = {'year': decade_order}
        category_sort_orders = {}
        for (listed_name, listed_key) in order_keys.items():
            sorted_identifiers = []
            for listed_ranking_entry_3 in sorted(entries, key=listed_key):
                sorted_identifiers.append(listed_ranking_entry_3['id'])
            category_sort_orders[listed_name] = sorted_identifiers
        result['orders'][category] = category_sort_orders
        for entry in entries:
            entry['values'] = {}
            for metric in ('listens', 'minutes', 'listen_share', 'time_share'):
                monthly_values = []
                for axis_month in axis:
                    if not axis_month['available']:
                        monthly_value = None
                    else:
                        monthly_value = lookup[axis_month['id']].get(entry['id'], {}).get(metric, 0)
                    monthly_values.append(monthly_value)
                entry['values'][metric] = monthly_values
        result[category] = entries
    return result


#Combine only monthly reports so yearly totals cannot be counted twice.
def compile_months(months, kind, key, start, end, label):
    count = len(months)
    if count == 1:
        report_word = 'report'
    else:
        report_word = 'reports'
    description = 'Compiled from ' + str(count) + ' monthly ' + report_word
    if kind == 'year' and count < 12:
        description += '; ' + str(12 - count) + ' months missing'
    if kind == 'year':
        source = key[:4] + '-13-all.json'
    else:
        source = 'all-time.json'
    monthly_day_counts = []
    for listed_month in months:
        monthly_day_counts.append(
            (date.fromisoformat(listed_month['end']) - date.fromisoformat(listed_month['start'])).days + 1,
        )
    days = sum(monthly_day_counts)
    albums_value = []
    for listed_month_2 in months:
        for listed_album_2 in listed_month_2['albums']:
            albums_value.append(listed_album_2)
    return {
        'id': key,
        'kind': kind,
        'start': start,
        'end': end,
        'label': label,
        'description': description,
        'source': source,
        'days_covered': days,
        'albums': albums_value,
    }


#Merge repeated albums when writing a yearly or all-time JSON file.
def compilation_json(period):
    albums = {}
    for raw in period['albums']:
        key = raw['id']
        if key not in albums:
            if raw['artist'] == UNKNOWN:
                artist = ''
            else:
                artist = raw['artist']
            albums[key] = {
                'albumname': raw['name'],
                'albumartist': artist,
                'listencount': 0,
                'time': 0,
                'year': '',
                'genre': '',
            }
        album = albums[key]
        album['listencount'] += raw['listens']
        album['time'] += raw['seconds']
        if raw['year']:
            album['year'] = raw['year']
        if raw['genres'] != [UNKNOWN]:
            if len(raw['genres']) == 1:
                album['genre'] = raw['genres'][0]
            else:
                album['genre'] = raw['genres']
    named = {}
    for album in albums.values():
        artist = album['albumartist']
        if artist:
            name = artist + '/' + album['albumname']
        else:
            name = album['albumname']
        named[name] = album
    album_durations = []
    for listed_album in albums.values():
        album_durations.append(listed_album['time'])
    return {
        'label': period['label'],
        'description': period['description'],
        'startdate': period['start'].replace('-', '/'),
        'enddate': period['end'].replace('-', '/'),
        'totaltime': sum(album_durations),
        'albums': named,
    }


#Write a temporary file first so an interrupted save cannot leave half a JSON file.
def write_json(path, data, pretty=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=path.parent, delete=False) as handle:
            temporary = Path(handle.name)
            if pretty:
                json_indentation = 4
            else:
                json_indentation = None
            if pretty:
                json_separators = None
            else:
                json_separators = (',', ':')
            json.dump(
                data,
                handle,
                ensure_ascii=False,
                indent=json_indentation,
                separators=json_separators,
                allow_nan=False,
            )
            handle.write('\n')
        os.replace(temporary, path)
    finally:
        if temporary and temporary.exists():
            temporary.unlink()


#Read the monthly reports, create the compilations, and save the website data.
#Always build from monthly files. Old and newly generated annual files must
#never be counted as extra listens on the next run.
def build(input_dir, output, art_dir, art_url):
    print("crunchin' da numbers...", flush=True)
    monthly_file_paths = []
    for input_file in input_dir.iterdir():
        if input_file.is_file() and MONTH_FILE.fullmatch(input_file.name) and (not YEAR_FILE.fullmatch(input_file.name)) and (input_file.resolve() != output.resolve()):
            monthly_file_paths.append(input_file)
    paths = sorted(monthly_file_paths)
    if not paths:
        raise ValueError(f'no monthly YYYY-MM[-name].json files found in {input_dir}')
    (months, seen) = ([], set())
    for path in paths:
        try:
            period = read_period(path, art_dir, art_url)
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise ValueError(f'{path.name}: {exc}') from exc
        if period['id'] in seen:
            raise ValueError(f"duplicate period {period['id']}: {path.name}")
        seen.add(period['id'])
        months.append(period)


    #Use these fields to order the entries.
    def get_start_sort_value(period_entry):
        return period_entry['start']
    months.sort(key=get_start_sort_value)
    annuals = []
    report_years = set()
    for listed_month_3 in months:
        report_years.add(int(listed_month_3['id'][:4]))
    for year in sorted(report_years):
        group = []
        for listed_month_4 in months:
            if listed_month_4['id'].startswith(str(year) + '-'):
                group.append(listed_month_4)
        annuals.append(
            compile_months(
                group,
                'year',
                str(year) + '-all',
                f'{year}-01-01',
                f'{year}-12-31',
                f'{year} — Whole year',
            ),
        )
    all_time = compile_months(months, 'all', 'all-time', months[0]['start'], months[-1]['end'], 'All time')
    periods = []
    for listed_period_entry_3 in months + annuals + [all_time]:
        periods.append(summarize(listed_period_entry_3))


    #Use these fields to order the entries.
    def get_start_and_kind_sort_value(period_entry):
        return (period_entry['start'], {
            'year': 0,
            'month': 1,
            'all': 2,
        }[period_entry['kind']])
    periods.sort(key=get_start_and_kind_sort_value)
    monthly_periods = []
    for listed_period_entry_4 in periods:
        if listed_period_entry_4['kind'] == 'month':
            monthly_periods.append(listed_period_entry_4)
    payload = {
        'schema_version': 1,
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'methodology': {
            'default_metric': 'seconds',
            'time_unit': 'seconds',
            'unknown': UNKNOWN,
            'shares': 'Includes all listening, including Unknown. List genre tags split weight equally.',
            'trends': 'Monthly files only; missing calendar months are null, absent albums in available months are zero.',
            'compilations': 'Yearly and all-time figures are built from available monthly reports only.',
        },
        'default_period': months[-1]['id'],
        'periods': periods,
        'trends': make_trends(monthly_periods),
    }
    payload['history'] = enrich_history(periods)
    for annual in annuals:
        write_json(
            input_dir / (annual['id'][:4] + '-13-all.json'),
            compilation_json(annual),
            pretty=True,
        )
    write_json(input_dir / 'all-time.json', compilation_json(all_time), pretty=True)
    write_json(output, payload)
    return payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input-dir', type=Path, default=Path('assets/statfiles'))
    parser.add_argument(
        '--output',
        type=Path,
        default=Path('assets/statfiles/music-stats.json'),
    )
    parser.add_argument('--artwork-dir', type=Path, default=Path('assets/albumart'))
    parser.add_argument('--artwork-url', default='/assets/albumart')
    args = parser.parse_args()
    try:
        data = build(args.input_dir, args.output, args.artwork_dir, args.artwork_url)
    except (OSError, ValueError) as exc:
        print(f'Error: {exc}', file=sys.stderr)
        return 1
    annual_report_flags = []
    for listed_period_entry_5 in data['periods']:
        annual_report_flags.append(listed_period_entry_5['kind'] == 'year')
    print(
        f"Wrote {args.output}: {len(data['trends']['months'])} calendar months, {sum(annual_report_flags)} yearly compilations, and all time.",
    )
    return 0
if __name__ == '__main__':
    sys.exit(main())
