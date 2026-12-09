from pathlib import Path
import subprocess

import app


ENV_PATH = Path('/etc/occ-assist.env')
ENV_KEY = 'OCC_ASSIST_BODS_FEED_ID'


def update_feed_id(feed_id: int) -> bool:
    lines = ENV_PATH.read_text(encoding='utf-8').splitlines()
    updated = False
    for index, line in enumerate(lines):
        if line.startswith(f'{ENV_KEY}='):
            lines[index] = f'{ENV_KEY}={feed_id}'
            updated = True
            break
    if not updated:
        lines.append(f'{ENV_KEY}={feed_id}')

    ENV_PATH.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return updated


def main() -> None:
    current_feed_id = int(app.app.config['BODS_FEED_ID'])
    latest_feed_id = app.discover_bngn_feed_id(current_feed_id)
    if latest_feed_id == current_feed_id:
        print(f'BNGN feed ID remains {current_feed_id}.')
        return

    update_feed_id(latest_feed_id)
    subprocess.run(['systemctl', 'restart', 'occ-assist.service'], check=True)
    print(f'Updated BNGN feed ID from {current_feed_id} to {latest_feed_id}.')


if __name__ == '__main__':
    main()
