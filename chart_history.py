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
    return date(number // 12, number % 12 + 1, 1).strftime('%B %Y')


def pct(value, total):
    if total:
        return round(100 * value / total, 4)
    else:
        return None


def album_label(row):
    return f"{row['artist']} — {row['name']}"


def board(title, description, rows, *columns):
    column_definitions = []
    for (listed_dictionary_key, listed_label, listed_value_format) in columns:
        column_definitions.append(
            {
                'key': listed_dictionary_key,
                'label': listed_label,
                'format': listed_value_format,
            },
        )
    return {
        'title': title,
        'description': description,
        'rows': rows,
        'columns': column_definitions,
    }
ALBUM = ('album', 'Album', 'text')
PLAYS = ('listens', 'Plays', 'number')
MINUTES = ('minutes', 'Minutes', 'number')
MONTH = ('month', 'Month', 'text')


#Walk through the months in order so each history stops at the selected month.
def enrich_history(periods):
    months = []
    for listed_period_entry in periods:
        if listed_period_entry['kind'] == 'month':
            months.append(listed_period_entry)


    #Use these fields to order the entries.
    def get_start_sort_value(period_entry):
        return period_entry['start']
    months.sort(key=get_start_sort_value)
    numbers = []
    for listed_period_entry_2 in months:
        numbers.append(month_number(listed_period_entry_2['id']))
    available = set(numbers)
    lookup = {}
    for listed_period_entry_3 in months:
        lookup[month_number(listed_period_entry_3['id'])] = listed_period_entry_3
    annuals = []
    for listed_period_entry_4 in periods:
        if listed_period_entry_4['kind'] == 'year':
            annuals.append(listed_period_entry_4)
    if months:
        first_report_month = months[0]['id']
    else:
        first_report_month = None
    if months:
        last_report_month = months[-1]['id']
    else:
        last_report_month = None
    if numbers:
        missing_month_names = []
        for listed_current_month_number in range(numbers[0], numbers[-1] + 1):
            if listed_current_month_number not in available:
                missing_month_names.append(month_label(listed_current_month_number))
        missing_month_labels = missing_month_names
    else:
        missing_month_labels = []
    coverage = {
        'months': len(months),
        'start': first_report_month,
        'end': last_report_month,
        'missing': missing_month_labels,
    }
    result = {
        'version': 1,
        'coverage': coverage,
        'definitions': {
            'chart_limit': TOP,
            'comeback_gap': COMEBACK_GAP,
            'resurrection_gap': RESURRECTION_GAP,
            'perennial_months': PERENNIAL_MONTHS,
            'note': 'Records use available monthly reports and ordinal ranks with the existing title/artist tie-break. Annual rankings are excluded. Missing months break confirmed streaks and cannot prove an absence. All-time means available monthly history.',
            'repeat_rate': "Plays after each album's first play in the selected month / total album plays.",
            'first_seen': 'First observed in available logs; an earlier annual report also establishes that an album was previously played. Missing logs can hide earlier plays.',
        },
        'by_metric': {},
    }
    #Keep separate chart histories for play rankings and time rankings.
    for metric in ('listens', 'seconds'):
        (states, seen, last_played, last_top10) = ({}, set(), {}, {})
        (comebacks, resurrections, domination) = ([], [], [])
        by_month = {}
        if metric == 'seconds':
            basis = 'listening time'
        else:
            basis = 'album plays'
        for period in months:
            current_month_number = month_number(period['id'])
            rows = period['rankings']['albums'][metric]
            current = {}
            for listed_ranking_entry in rows:
                current[listed_ranking_entry['id']] = listed_ranking_entry
            previous_period = lookup.get(current_month_number - 1)
            if previous_period:
                previous_values = {}
                for listed_ranking_entry_13 in previous_period['rankings']['albums'][metric]:
                    previous_values[listed_ranking_entry_13['id']] = listed_ranking_entry_13
                previous = previous_values
            else:
                previous = None
            known_before = set(seen)
            for annual in annuals:
                if annual['end'] < period['start']:
                    previous_annual_album_ids = []
                    for listed_ranking_entry_15 in annual['rankings']['albums'][metric]:
                        previous_annual_album_ids.append(listed_ranking_entry_15['id'])
                    known_before.update(previous_annual_album_ids)
            fresh = []
            for listed_ranking_entry_2 in rows:
                if listed_ranking_entry_2['id'] not in known_before:
                    fresh.append(listed_ranking_entry_2)
            retained = []
            for listed_ranking_entry_3 in rows:
                if previous is not None and listed_ranking_entry_3['id'] in previous:
                    retained.append(listed_ranking_entry_3)
            turnover = []
            for listed_ranking_entry_4 in rows:
                if previous is not None and listed_ranking_entry_4['id'] not in previous:
                    turnover.append(listed_ranking_entry_4)
            (total_plays, total_time) = (period['summary']['listens'], period['summary']['seconds'])
            (metrics, boards, album_history) = ([], {}, {})


            def add(key, label, value, unit, description, ranking):
                metrics.append(
                    {
                        'id': key,
                        'label': label,
                        'value': value,
                        'unit': unit,
                        'description': description,
                    },
                )
                boards[key] = ranking


            def simple(ranking_entry):
                return {
                    'album': album_label(ranking_entry),
                    'listens': ranking_entry['listens'],
                    'minutes': ranking_entry['minutes'],
                    'rank': ranking_entry['rank'],
                    'seconds': ranking_entry['seconds'],
                }
            if previous is not None:
                turnover_percentage = pct(len(turnover), len(rows))
            else:
                turnover_percentage = None
            if previous is None:
                turnover_description = "Albums absent from the previous month's listening. A missing previous report makes the rate unavailable."
            else:
                turnover_description = f"{len(turnover)} of {len(rows)} albums were absent from {previous_period['label']}."
            turnover_album_rows = []
            for listed_ranking_entry_5 in turnover:
                turnover_album_rows.append(simple(listed_ranking_entry_5))
            add(
                'turnover',
                'Catalogue turnover',
                turnover_percentage,
                '%',
                "Share of this month's distinct albums absent from the preceding calendar month's report.",
                board('Catalogue turnover', turnover_description, turnover_album_rows, ALBUM, PLAYS, MINUTES),
            )
            repeat_rows = []
            for listed_ranking_entry_6 in rows:
                if listed_ranking_entry_6['listens'] > 1:
                    repeat_rows.append(
                        dict(simple(listed_ranking_entry_6), repeats=listed_ranking_entry_6['listens'] - 1),
                    )


            #Use these fields to order the entries.
            def get_repeats_and_album_sort_value(ranking_entry):
                return (-ranking_entry['repeats'], ranking_entry['album'].casefold())
            repeat_rows.sort(key=get_repeats_and_album_sort_value)
            add(
                'repeat',
                'Repeat rate',
                pct(total_plays - len(rows), total_plays),
                '%',
                result['definitions']['repeat_rate'],
                board(
                    'Repeat listening',
                    result['definitions']['repeat_rate'],
                    repeat_rows,
                    ALBUM,
                    ('repeats', 'Repeat plays', 'number'),
                    PLAYS,
                    MINUTES,
                ),
            )
            if metric == 'seconds':
                share_key = 'time_share'
            else:
                share_key = 'listen_share'
            rotation = rows[:10]
            top_ten_listening_values = []
            for listed_ranking_entry_7 in rotation:
                top_ten_listening_values.append(listed_ranking_entry_7[metric])
            all_album_listening_values = []
            for listed_ranking_entry_8 in rows:
                all_album_listening_values.append(listed_ranking_entry_8[metric])
            top_ten_album_rows = []
            for listed_ranking_entry_9 in rotation:
                top_ten_album_rows.append(
                    dict(simple(listed_ranking_entry_9), share=listed_ranking_entry_9[share_key]),
                )
            add(
                'rotation',
                'Top 10 concentration',
                pct(sum(top_ten_listening_values), sum(all_album_listening_values)),
                '%',
                f"Share of this month's {basis} accounted for by its Top 10 albums.",
                board(
                    'Rotation concentration',
                    f"Top 10 albums ranked by {basis}; percentages use the entire month's listening.",
                    top_ten_album_rows,
                    ALBUM,
                    ('share', 'Month share', 'percent'),
                    PLAYS,
                    MINUTES,
                ),
            )
            dated = []
            for ranking_entry in rows:
                match = re.match('^(\\d{4})(?:$|[-/])', ranking_entry.get('year', ''))
                if match and 1000 <= int(match[1]) <= 2999:
                    dated.append(dict(simple(ranking_entry), year=int(match[1])))
            for (key, label, reverse) in (('oldest', 'Oldest album', False), ('newest', 'Newest album', True)):


                #Use these fields to order the entries.
                def get_year_and_album_sort_value(ranking_entry):
                    if reverse:
                        release_year_sort_value = -ranking_entry['year']
                    else:
                        release_year_sort_value = ranking_entry['year']
                    return (release_year_sort_value, ranking_entry['album'].casefold())
                dated_order = sorted(dated, key=get_year_and_album_sort_value)
                if dated_order:
                    release_year = dated_order[0]['year']
                else:
                    release_year = None
                if dated_order:
                    dated_album_name = dated_order[0]['album']
                else:
                    dated_album_name = 'No release years available.'
                add(
                    key,
                    label,
                    release_year,
                    'year',
                    dated_album_name,
                    board(
                        label + 's',
                        f'Release years for {len(dated)} of {len(rows)} albums. Untagged years are excluded; equal years are tied.',
                        dated_order,
                        ALBUM,
                        ('year', 'Release year', 'year'),
                        PLAYS,
                        MINUTES,
                    ),
                )
            new_album_play_counts = []
            for listed_ranking_entry_10 in fresh:
                new_album_play_counts.append(listed_ranking_entry_10['listens'])
            new_album_rows = []
            for listed_ranking_entry_11 in fresh:
                new_album_rows.append(simple(listed_ranking_entry_11))
            add(
                'new_entries',
                'New-entry share',
                pct(sum(new_album_play_counts), total_plays),
                '%',
                result['definitions']['first_seen'],
                board(
                    'New entries',
                    result['definitions']['first_seen'],
                    new_album_rows,
                    ALBUM,
                    PLAYS,
                    MINUTES,
                ),
            )
            previous_rows = []
            if previous is not None:
                for (album_identifier, old) in previous.items():
                    if album_identifier in current:
                        status_value = 'Retained'
                    else:
                        status_value = 'Not played'
                    if album_identifier in current:
                        listens_value = current[album_identifier]['listens']
                    else:
                        listens_value = 0
                    previous_rows.append(
                        {
                            'album': album_label(old),
                            'status': status_value,
                            'listens': listens_value,
                        },
                    )


                #Use these fields to order the entries.
                def get_status_and_album_sort_value(ranking_entry):
                    return (ranking_entry['status'] != 'Retained', ranking_entry['album'].casefold())
                previous_rows.sort(key=get_status_and_album_sort_value)
            if previous is not None:
                retention_percentage = pct(len(retained), len(previous))
            else:
                retention_percentage = None
            if previous is None:
                retention_description = 'No previous calendar-month report is available.'
            else:
                retention_description = f"{len(retained)} of {len(previous)} albums from {previous_period['label']} returned."
            add(
                'retention',
                'Retention rate',
                retention_percentage,
                '%',
                "Share of the preceding calendar month's distinct albums played again this month.",
                board(
                    'Album retention',
                    retention_description,
                    previous_rows,
                    ALBUM,
                    ('status', 'This month', 'text'),
                    PLAYS,
                ),
            )
            if rows:
                winner = rows[0]
            else:
                winner = None
            if winner:
                monthly_listening_values = []
                for listed_ranking_entry_14 in rows:
                    monthly_listening_values.append(listed_ranking_entry_14[metric])
                dominance = pct(winner[metric], sum(monthly_listening_values))
            else:
                dominance = None
            if winner:
                winning_album_name = album_label(winner)
            else:
                winning_album_name = 'No listening recorded.'
            album_share_rows = []
            for listed_ranking_entry_12 in rows:
                album_share_rows.append(
                    dict(simple(listed_ranking_entry_12), share=listed_ranking_entry_12[share_key]),
                )
            add(
                'domination',
                'No. 1 domination',
                dominance,
                '%',
                winning_album_name,
                board(
                    'Chart domination',
                    f"Share of the month's {basis} occupied by each ranked album.",
                    album_share_rows,
                    ALBUM,
                    ('rank', 'Rank', 'number'),
                    ('share', 'Month share', 'percent'),
                    PLAYS,
                    MINUTES,
                ),
            )
            if winner:
                domination.append(dict(simple(winner), month=period['label'], share=dominance))
            (month_comebacks, month_resurrections) = ([], [])
            for ranking_entry in rows:
                album_identifier = ranking_entry['id']
                #Each album keeps its first appearance, peak, and running streaks.
                state = states.setdefault(
                    album_identifier,
                    {
                        'album': album_label(ranking_entry),
                        'artist': ranking_entry['artist'],
                        'id': album_identifier,
                        'months': 0,
                        'top10': 0,
                        'number_ones': 0,
                        'best_rank': ranking_entry['rank'],
                        'longest_run': 0,
                        'longest_no1': 0,
                        'run': 0,
                        'no1_run': 0,
                        'last_chart': None,
                        'last_no1': None,
                        'threshold_last': {},
                        'threshold_run': {},
                        'threshold_lower': {},
                        'total': 0,
                        'first_appearance': period['label'],
                        'max_monthly_listens': 0,
                        'max_listens_month': '',
                    },
                )
                if ranking_entry['listens'] > state['max_monthly_listens']:
                    state['max_monthly_listens'] = ranking_entry['listens']
                    state['max_listens_month'] = period['label']
                state['total'] += ranking_entry[metric]
                state['best_rank'] = min(state['best_rank'], ranking_entry['rank'])
                if ranking_entry['rank'] <= TOP:
                    state['months'] += 1
                    if state['last_chart'] == current_month_number - 1:
                        state['run'] = state['run'] + 1
                    else:
                        state['run'] = 1
                    state['longest_run'] = max(state['longest_run'], state['run'])
                    state['last_chart'] = current_month_number
                if ranking_entry['rank'] == 1:
                    state['number_ones'] += 1
                    if state['last_no1'] == current_month_number - 1:
                        state['no1_run'] = state['no1_run'] + 1
                    else:
                        state['no1_run'] = 1
                    state['longest_no1'] = max(state['longest_no1'], state['no1_run'])
                    state['last_no1'] = current_month_number
                if ranking_entry['rank'] <= 10:
                    state['top10'] += 1
                details = {}
                #A streak only continues through consecutive available months.
                for threshold in (5, 10, 25):
                    last = state['threshold_last'].get(threshold)
                    qualifies = ranking_entry['rank'] <= threshold
                    run = 0
                    lower = False
                    if qualifies:
                        if last == current_month_number - 1:
                            run = state['threshold_run'].get(threshold, 0) + 1
                        else:
                            run = 1
                        if last == current_month_number - 1:
                            lower = state['threshold_lower'].get(threshold, False)
                        else:
                            lower = current_month_number - 1 not in available


                    def appearance(index):
                        if index is not None:
                            return {
                                'month': month_label(index),
                                'months_ago': current_month_number - index,
                            }
                        else:
                            return None
                    if qualifies:
                        latest_appearance_month = current_month_number
                    else:
                        latest_appearance_month = last
                    details[str(threshold)] = {
                        'streak': run,
                        'streak_is_minimum': lower,
                        'latest': appearance(latest_appearance_month),
                        'previous': appearance(last),
                    }
                    state['threshold_run'][threshold] = run
                    state['threshold_lower'][threshold] = lower
                    if qualifies:
                        state['threshold_last'][threshold] = current_month_number
                album_history[album_identifier] = {
                    'first_appearance': state['first_appearance'],
                    'max_monthly_listens': state['max_monthly_listens'],
                    'max_listens_month': state['max_listens_month'],
                    **details,
                }
                last = last_played.get(album_identifier)
                if last is not None:
                    gap = current_month_number - last - 1
                else:
                    gap = 0
                is_confirmed_comeback = gap >= COMEBACK_GAP
                if is_confirmed_comeback:
                    comeback_months_available = []
                    for listed_dictionary_key_2 in range(last + 1, current_month_number):
                        comeback_months_available.append(listed_dictionary_key_2 in available)
                    is_confirmed_comeback = all(comeback_months_available)
                if is_confirmed_comeback:
                    event = dict(simple(ranking_entry), month=period['label'], away=gap, previous=month_label(last))
                    month_comebacks.append(event)
                    comebacks.append(event)
                if ranking_entry['rank'] <= 10:
                    last = last_top10.get(album_identifier)
                    if last is not None:
                        gap = current_month_number - last - 1
                    else:
                        gap = 0
                    is_confirmed_resurrection = gap >= RESURRECTION_GAP
                    if is_confirmed_resurrection:
                        resurrection_months_available = []
                        for listed_dictionary_key_3 in range(last + 1, current_month_number):
                            resurrection_months_available.append(listed_dictionary_key_3 in available)
                        is_confirmed_resurrection = all(resurrection_months_available)
                    if is_confirmed_resurrection:
                        event = dict(simple(ranking_entry), month=period['label'], away=gap, previous=month_label(last))
                        month_resurrections.append(event)
                        resurrections.append(event)
                    last_top10[album_identifier] = current_month_number
                last_played[album_identifier] = current_month_number
            seen.update(current)


            def return_board(title, events, gap, scope):
                return board(
                    title,
                    f'{scope} Returned after at least {gap} confirmed months away. Missing reports cannot establish an absence.',
                    events,
                    ALBUM,
                    MONTH,
                    ('away', 'Months away', 'number'),
                    ('previous', 'Previous appearance', 'text'),
                    ('rank', 'Return rank', 'number'),
                    PLAYS,
                    MINUTES,
                )
            boards['comebacks'] = return_board(
                'Comebacks · ' + period['label'],
                month_comebacks,
                COMEBACK_GAP,
                'Away means absent from all listening. Ordered by current chart rank.',
            )
            boards['resurrections'] = return_board(
                'Resurrection chart · ' + period['label'],
                month_resurrections,
                RESURRECTION_GAP,
                'Away means outside the Top 10. Ordered by current chart rank.',
            )
            by_month[period['id']] = {
                'metrics': metrics,
                'boards': boards,
                'album_history': album_history,
            }


        #Use these fields to order the entries.
        def get_entry_sort_value(ranking_entry):
            return True


        def records(key, title, description, field, predicate=get_entry_sort_value):
            qualifying_album_states = []
            for listed_album_state_2 in states.values():
                if predicate(listed_album_state_2) and listed_album_state_2[field] > 0:
                    qualifying_album_states.append(listed_album_state_2)


            #Use these fields to order the entries.
            def get_total_and_album_sort_value(album_state):
                return (-album_state[field], -album_state['total'], album_state['album'].casefold())
            rows = sorted(qualifying_album_states, key=get_total_and_album_sort_value)
            record_rows = []
            for listed_album_state_3 in rows:
                record_rows.append(
                    {
                        'album': listed_album_state_3['album'],
                        'value': listed_album_state_3[field],
                        'peak': listed_album_state_3['best_rank'],
                    },
                )
            return board(
                title,
                description,
                record_rows,
                ALBUM,
                ('value', 'Months', 'number'),
                ('peak', 'Peak rank', 'number'),
            )
        boards = {}
        boards['longevity'] = records(
            'longevity',
            'Chart longevity',
            'Total months in the Top 20, including nonconsecutive appearances.',
            'months',
        )


        #Use these fields to order the entries.
        def get_months_and_number_ones_sort_value(album_state):
            return album_state['months'] >= PERENNIAL_MONTHS and album_state['number_ones'] == 0
        boards['perennials'] = records(
            'perennials',
            'The perennial favourites',
            'At least three Top 20 months, without ever reaching No. 1 in the available monthly reports.',
            'months',
            get_months_and_number_ones_sort_value,
        )
        boards['number_ones'] = records(
            'number_ones',
            'Most months at No. 1',
            'Total monthly No. 1 appearances, including nonconsecutive months.',
            'number_ones',
        )
        boards['top10'] = records(
            'top10',
            'Most Top 10 appearances',
            'Total monthly Top 10 appearances, including nonconsecutive months.',
            'top10',
        )
        boards['chart_runs'] = records(
            'chart_runs',
            'Longest uninterrupted chart run',
            'Most consecutive calendar months in the Top 20. Missing months break a confirmed run.',
            'longest_run',
        )
        boards['no1_runs'] = records(
            'no1_runs',
            'Longest No. 1 run',
            'Most consecutive calendar months at No. 1. Missing months break a confirmed run.',
            'longest_no1',
        )
        by_artist = {}
        for album_state in states.values():
            if album_state['months']:
                by_artist.setdefault(album_state['artist'].casefold(), []).append(album_state)
        single = []
        for listed_items in by_artist.values():
            if len(listed_items) == 1 and listed_items[0]['artist'] != 'Unknown':
                single.append(listed_items[0])


        #Use these fields to order the entries.
        def get_best_rank_and_months_and_artist_sort_value(album_state):
            return (-album_state['months'], album_state['best_rank'], album_state['artist'].casefold())
        single.sort(key=get_best_rank_and_months_and_artist_sort_value)
        one_album_artist_rows = []
        for listed_album_state in single:
            one_album_artist_rows.append(
                {
                    'artist': listed_album_state['artist'],
                    'album': listed_album_state['album'],
                    'months': listed_album_state['months'],
                    'peak': listed_album_state['best_rank'],
                },
            )
        boards['one_hit'] = board(
            'One-hit wonders',
            "Artists with exactly one distinct album ever reaching the Top 20 in the available monthly reports. This describes this chart history, not the artist's career.",
            one_album_artist_rows,
            ('artist', 'Artist', 'text'),
            ALBUM,
            ('months', 'Top 20 months', 'number'),
            ('peak', 'Peak rank', 'number'),
        )


        #Use these fields to order the entries.
        def get_month_and_share_and_album_sort_value(ranking_entry):
            return (-(ranking_entry['share'] or 0), ranking_entry['month'], ranking_entry['album'].casefold())
        domination.sort(key=get_month_and_share_and_album_sort_value)
        boards['domination'] = board(
            'Chart domination records',
            f'Months ranked by the percentage of {basis} occupied by the No. 1 album.',
            domination,
            MONTH,
            ALBUM,
            ('share', 'Month share', 'percent'),
            PLAYS,
            MINUTES,
        )


        #Use these fields to order the entries.
        def get_away_and_album_sort_value(ranking_entry):
            return (-ranking_entry[metric], -ranking_entry['away'], ranking_entry['album'].casefold())
        comebacks.sort(key=get_away_and_album_sort_value)


        #Use these fields to order the entries.
        def get_rank_and_away_and_album_sort_value(ranking_entry):
            return (ranking_entry['rank'], -ranking_entry['away'], ranking_entry['album'].casefold())
        resurrections.sort(key=get_rank_and_away_and_album_sort_value)
        boards['comebacks'] = board(
            'Comeback history',
            "Albums returning after at least three confirmed months absent from listening; ranked by their return month's listening volume.",
            comebacks,
            ALBUM,
            MONTH,
            ('away', 'Months away', 'number'),
            PLAYS,
            MINUTES,
        )
        boards['resurrections'] = board(
            'The resurrection chart',
            'Albums returning to the Top 10 after at least six confirmed months outside it; ranked by return position, then time away.',
            resurrections,
            ALBUM,
            MONTH,
            ('away', 'Months outside Top 10', 'number'),
            ('rank', 'Return rank', 'number'),
            PLAYS,
            MINUTES,
        )
        result['by_metric'][metric] = {
            'boards': boards,
            'by_month': by_month,
        }
    return result
