"""Lose restore acknowledgement after enqueue, reload, and recover by read-only lookup."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright
from local_extensions import file_restore
from web_journey import DESKTOP, browser_options, launch_browser


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--python', type=Path, required=True)
    browser_options(parser)
    args = parser.parse_args()
    with TemporaryDirectory(prefix='laila-restore-') as temp, sync_playwright() as pw:
        browser = launch_browser(pw, args)
        page = browser.new_page(viewport=DESKTOP)
        file_restore(page, str(args.python.absolute()), Path(temp) / 'source', lost_ack=True)
        browser.close()


if __name__ == '__main__':
    main()
