import app


def main() -> None:
    for operator_code in app.TRACKING_OPERATOR_CONFIGS:
        if operator_code == 'BNGN':
            continue
        cache = app.refresh_operator_gtfs_cache(operator_code)
        print(
            f"{operator_code}: {cache.get('routeCount', 0)} routes "
            f"and {len(cache.get('stops', []))} stops"
        )


if __name__ == '__main__':
    main()
