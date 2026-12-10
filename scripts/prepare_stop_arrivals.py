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
                arrivals = app.build_stop_next_arrivals(
                    stop,
                    trip_schedules,
                    now,
                    max_results=30,
                    service_calendar=service_calendar,
                )
                for arrival in arrivals:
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
