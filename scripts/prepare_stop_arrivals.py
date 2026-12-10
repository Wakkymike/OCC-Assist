import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import app


DB_PATH = Path('/var/www/occ-assist/instance/gtfs/stop-arrivals.db')


def main() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as database:
        database.executescript(
            '''
            DROP TABLE IF EXISTS stop_arrivals;
            DROP TABLE IF EXISTS stop_metadata;
            CREATE TABLE stop_metadata (
                operator_code TEXT NOT NULL,
                stop_id TEXT NOT NULL,
                naptan TEXT NOT NULL,
                name TEXT NOT NULL,
                latitude REAL NOT NULL,
                longitude REAL NOT NULL,
                PRIMARY KEY (operator_code, stop_id)
            );
            CREATE TABLE stop_arrivals (
                operator_code TEXT NOT NULL,
                stop_id TEXT NOT NULL,
                trip_id TEXT NOT NULL,
                route_id TEXT NOT NULL,
                route_label TEXT NOT NULL,
                direction TEXT NOT NULL,
                scheduled_time TEXT NOT NULL,
                destination TEXT NOT NULL,
                board_number TEXT NOT NULL,
                origin_departure_time TEXT NOT NULL,
                PRIMARY KEY (operator_code, stop_id, trip_id, scheduled_time)
            );
            '''
        )

        now = datetime.now(timezone.utc)
        for operator_code in app.TRACKING_OPERATOR_CONFIGS:
            cache = app.load_operator_gtfs_cache(operator_code)
            if cache is None:
                continue
            trip_schedules = cache.get('tripSchedules', {})
            service_calendar = cache.get('serviceCalendar', {})
            route_labels = {
                str(route.get('id') or '').strip(): str(route.get('lineName') or route.get('label') or route.get('id') or '').strip()
                for route in cache.get('routes', [])
                if isinstance(route, dict)
            }
            for stop in cache.get('stops', []):
                if not isinstance(stop, dict):
                    continue
                stop_id = str(stop.get('stopId') or stop.get('id') or '').strip()
                if not stop_id:
                    continue
                database.execute(
                    'INSERT OR REPLACE INTO stop_metadata VALUES (?, ?, ?, ?, ?, ?)',
                    (
                        operator_code,
                        stop_id,
                        str(stop.get('naptan') or stop.get('stopCode') or stop_id),
                        str(stop.get('name') or stop_id),
                        float(stop.get('latitude', 0.0)),
                        float(stop.get('longitude', 0.0)),
                    ),
                )
                arrivals = []
                stop_match_keys = app.collect_stop_match_keys(stop)
                stop_trip_index = app.build_stop_trip_index(trip_schedules)
                candidate_trip_ids = set()
                for key in stop_match_keys:
                    candidate_trip_ids.update(stop_trip_index.get(key, ()))
                for trip_id in candidate_trip_ids:
                    schedule = trip_schedules.get(trip_id)
                    if not isinstance(schedule, dict):
                        continue
                    schedule_stops = schedule.get('stops', [])
                    if not isinstance(schedule_stops, list):
                        continue
                    first_stop = next((entry for entry in schedule_stops if isinstance(entry, dict)), None)
                    first_stop_time = app.get_schedule_time_value(first_stop) if first_stop else ''
                    for schedule_entry in schedule_stops:
                        if not isinstance(schedule_entry, dict):
                            continue
                        if not app.stop_matches_schedule_entry(stop, schedule_entry):
                            continue
                        arrival_time = app.get_schedule_time_value(schedule_entry)
                        if not arrival_time:
                            continue
                        scheduled_at = app.build_scheduled_stop_datetime(now, arrival_time, first_stop_time)
                        if scheduled_at is None or scheduled_at < now - app.timedelta(minutes=5):
                            continue
                        arrivals.append(
                            {
                                'tripId': trip_id,
                                'routeId': str(schedule.get('routeId') or ''),
                                'scheduledTime': app.format_local_clock_time(scheduled_at),
                                'destination': app.schedule_destination_name(schedule),
                                'blockId': str(schedule.get('blockId') or ''),
                                'originDepartureTime': first_stop_time,
                                'direction': str(schedule.get('direction') or 'unknown'),
                            }
                        )
                        break
                arrivals.sort(key=lambda item: item.get('scheduledTime') or '')
                for arrival in arrivals[:30]:
                    route_id = str(arrival.get('routeId') or '')
                    database.execute(
                        'INSERT OR REPLACE INTO stop_arrivals VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                        (
                            operator_code,
                            stop_id,
                            str(arrival.get('tripId') or ''),
                            route_id,
                            route_labels.get(route_id, route_id),
                            str(arrival.get('direction') or 'unknown'),
                            str(arrival.get('scheduledTime') or ''),
                            str(arrival.get('destination') or 'Unknown'),
                            str(arrival.get('blockId') or ''),
                            str(arrival.get('originDepartureTime') or ''),
                        ),
                    )
            database.commit()
            print(f'{operator_code}: prepared stop arrivals')


if __name__ == '__main__':
    main()
