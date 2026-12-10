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
