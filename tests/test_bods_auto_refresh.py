import app as app_module


def test_prepare_database_runs_data_health_auto_refresh(monkeypatch):
    calls = []
    monkeypatch.setattr(app_module, 'init_db', lambda: None)
    monkeypatch.setattr(app_module, 'maybe_auto_refresh_data_health_status', lambda: calls.append(True))

    with app_module.app.test_request_context('/'):
        app_module.prepare_database()

    assert calls == [True]


def test_gtfs_manual_lock_defaults_to_auto_updates(monkeypatch, tmp_path):
    monkeypatch.setattr(app_module, 'GTFS_MANUAL_LOCK_PATH', tmp_path / 'manual-lock.json')

    assert app_module.load_gtfs_manual_lock_state() is False


def test_auto_download_route_prefix_uses_only_explicit_config(monkeypatch):
    monkeypatch.setattr(app_module, 'GTFS_ALLOWED_ROUTE_PREFIXES', [])

    assert app_module.get_gtfs_auto_download_route_prefix_filter() == []


def test_discover_bngn_feed_id_returns_new_matching_id(monkeypatch):
    def fake_fetch(feed_id=None, timeout=20):
        if feed_id == '25665':
            return [{'operator': 'BNGN'}], ''
        return [], ''

    monkeypatch.setattr(app_module, 'fetch_bods_vehicles', fake_fetch)

    assert app_module.discover_bngn_feed_id(25664, scan_range=2) == 25665


def test_discover_bngn_feed_id_keeps_current_when_no_match(monkeypatch):
    monkeypatch.setattr(app_module, 'fetch_bods_vehicles', lambda feed_id=None, timeout=20: ([], ''))

    assert app_module.discover_bngn_feed_id(25664, scan_range=2) == 25664


def test_bngn_timetable_selection_requires_bngn_specific_dataset():
    assert app_module.is_bods_timetable_dataset_for_noc(
        {'description': 'Bee Network BNGN'},
        'BNGN',
    )
    assert not app_module.is_bods_timetable_dataset_for_noc(
        {'description': 'Bee Network BNML'},
        'BNGN',
    )


def test_tracking_operator_configs_include_requested_feeds():
    assert app_module.get_tracking_operator_config('BNDB')['feedId'] == '25671'
    assert app_module.get_tracking_operator_config('BNFM')['feedId'] == '25670'
    assert app_module.get_tracking_operator_config('BNSM')['feedId'] == '25669'
    assert app_module.get_tracking_operator_config('BNML')['feedId'] == '25668'
    assert app_module.get_tracking_operator_config('BNVB')['feedId'] == '25667'
    assert app_module.get_tracking_operator_config('GNW')['feedId'] == '26695'
    assert app_module.get_tracking_operator_config('GNW')['timetableNoc'] == 'MNGN'
    assert app_module.get_tracking_operator_config('GNW')['timetableDatasetId'] == '26674'


def test_bngn_feed_config_uses_live_environment_feed_id(monkeypatch):
    monkeypatch.setitem(app_module.app.config, 'BODS_FEED_ID', '25665')

    assert app_module.get_tracking_operator_config('BNGN')['feedId'] == '25665'


def test_naptan_merseyside_coordinates_are_loaded(monkeypatch, tmp_path):
    naptan_path = tmp_path / 'naptan-merseyside.csv'
    naptan_path.write_text(
        'ATCOCode,Longitude,Latitude\n2800S12345A,-3.0123,53.4567\n',
        encoding='utf-8',
    )
    monkeypatch.setattr(app_module, 'NAPTAN_MERSEYSIDE_PATH', naptan_path)

    assert app_module.load_naptan_merseyside_stop_coordinates() == {
        '2800S12345A': (-3.0123, 53.4567),
    }


def test_merge_operator_stop_arrivals_sorts_and_labels():
    merged = app_module.merge_operator_stop_arrivals(
        [
            ('BNGN', 'Bee Network', [{'countdownSeconds': 120, 'service': '471'}]),
            ('GNW', 'GNW Birkenhead', [{'countdownSeconds': 60, 'service': '413'}]),
        ],
        max_results=30,
    )

    assert [arrival['operatorCode'] for arrival in merged] == ['GNW', 'BNGN']
    assert [arrival['operatorLabel'] for arrival in merged] == ['GNW Birkenhead', 'Bee Network']


def test_stop_arrivals_cache_returns_saved_payload(monkeypatch):
    monkeypatch.setattr(app_module, '_stop_arrivals_cache', {})
    app_module.save_cached_operator_stop_arrivals(
        '1800SG44991',
        [{'countdownSeconds': 60}],
        {'id': '1800SG44991', 'name': 'A34 Bridge'},
    )

    assert app_module.get_cached_operator_stop_arrivals('1800SG44991') == [{'countdownSeconds': 60}]
    assert app_module.get_cached_stop_payload('1800SG44991')['name'] == 'A34 Bridge'


def test_route_shapes_are_capped_to_four_patterns(monkeypatch, tmp_path):
    monkeypatch.setattr(app_module, 'GTFS_ALLOWED_AGENCY_ID', '')
    (tmp_path / 'routes.txt').write_text(
        'route_id,agency_id,route_short_name,route_long_name\n'
        'route-1,,1,Test route\n',
        encoding='utf-8',
    )
    (tmp_path / 'trips.txt').write_text(
        'route_id,service_id,trip_id,shape_id,direction_id\n'
        'route-1,service-1,trip-1,shape-1,0\n'
        'route-1,service-1,trip-2,shape-2,1\n'
        'route-1,service-1,trip-3,shape-3,0\n'
        'route-1,service-1,trip-4,shape-4,1\n'
        'route-1,service-1,trip-5,shape-5,0\n'
        'route-1,service-1,trip-6,shape-6,1\n',
        encoding='utf-8',
    )
    shape_rows = ['shape_id,shape_pt_lat,shape_pt_lon,shape_pt_sequence']
    for index in range(1, 7):
        shape_rows.extend([
            f'shape-{index},53.4,-3.0,{index}',
            f'shape-{index},53.5,-3.1,{index + 1}',
        ])
    (tmp_path / 'shapes.txt').write_text('\n'.join(shape_rows) + '\n', encoding='utf-8')

    parsed = app_module.parse_gtfs_routes_from_directory(tmp_path)

    assert len(parsed['featureCollection']['features']) == 4


def test_gnw_upload_processing_rejects_other_operator(monkeypatch):
    monkeypatch.setattr(app_module, 'load_naptan_merseyside_stop_coordinates', lambda: {})

    try:
        app_module.process_operator_gtfs_upload(b'', 'routes.zip', 'BNGN')
    except ValueError as error:
        assert 'Only GNW' in str(error)
    else:
        raise AssertionError('Expected other operators to be rejected')
