"""Polite, cached page fetching for the stage-2 detail-page scrapers.

Each vendor has a ``fetch_pages.py`` that reads its ``output.json`` and
calls :func:`fetch_many` to mirror every product/detail page into a local
``pages/`` directory. Pages are fetched with ``curl`` (real browser
User-Agent, follows redirects) which sails past the bot checks that block
``urllib``. Already-downloaded pages are skipped, so re-runs are cheap and
only new items hit the network.

The converters (``to_sdr_info_schema.py``) then read ``pages/<name>.html``
offline, using :func:`page_name` to map a URL to its filename.
"""

import random
import re
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)


def page_name(url: str) -> str:
    """Stable, filesystem-safe basename for a URL's cached page.

    Uses the last two path segments so different creators can't collide
    (``/krakenrf/krakensdr`` -> ``krakenrf-krakensdr``). Fragments and
    query strings are dropped.
    """
    parts = [p for p in urlsplit(url).path.split("/") if p]
    tail = "-".join(parts[-2:]) if parts else urlsplit(url).netloc
    return re.sub(r"[^A-Za-z0-9._-]+", "-", tail).strip("-").lower() or "index"


def fetch(url: str, dest: Path, *, timeout: int = 30, retries: int = 4) -> bool:
    """Download ``url`` to ``dest`` with ``curl``. Returns True on success
    or if the file is already cached. Retries with exponential backoff."""
    if dest.exists() and dest.stat().st_size > 0:
        return True

    dest.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(1, retries + 1):
        proc = subprocess.run(
            [
                "curl", "-sS", "-L", "--compressed",
                "-A", USER_AGENT,
                "-m", str(timeout),
                "-o", str(dest),
                "-w", "%{http_code}",
                url,
            ],
            capture_output=True,
            text=True,
        )
        code = (proc.stdout or "").strip()[-3:]
        if code == "200" and dest.exists() and dest.stat().st_size > 0:
            return True

        if dest.exists():
            dest.unlink()
        if attempt < retries:
            wait = 2.0 * (2 ** (attempt - 1)) + random.uniform(0, 1)
            print(
                f"  [{code or 'ERR'}] retry {attempt}/{retries - 1} "
                f"in {wait:.1f}s: {url}",
                file=sys.stderr,
            )
            time.sleep(wait)

    print(f"  FAILED after {retries} attempts: {url}", file=sys.stderr)
    return False


def fetch_many(
    urls, dest_dir, *, pause: float = 3.0, timeout: int = 30, retries: int = 4
) -> dict:
    """Fetch every URL in ``urls`` into ``dest_dir`` as ``<page_name>.html``.

    Sequential, with a polite randomised ``pause`` between *network* hits
    (cache hits don't wait). Returns a ``{url: Path}`` map for everything
    now available locally.
    """
    dest_dir = Path(dest_dir)
    available, fetched, cached, failed = {}, 0, 0, 0

    for url in urls:
        dest = dest_dir / f"{page_name(url)}.html"
        if dest.exists() and dest.stat().st_size > 0:
            cached += 1
            available[url] = dest
            continue

        if fetch(url, dest, timeout=timeout, retries=retries):
            fetched += 1
            available[url] = dest
        else:
            failed += 1
        time.sleep(pause + random.uniform(0, 1.5))

    print(
        f"{dest_dir}: {fetched} fetched, {cached} cached, {failed} failed "
        f"({len(available)} pages available)"
    )
    return available
