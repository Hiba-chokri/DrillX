#!/usr/bin/env python3
"""Check that DrillX answers GET /api/health with HTTP 200 and {"status": "ok"}.

Standard library only, so it runs with any Python 3 on the host (used by the
Makefile) without the project's virtual environment.

    python3 scripts/check_health.py http://localhost:8000 [--timeout 5] [--quiet]

Exit code 0 when healthy, 1 otherwise, with a one-line reason on stderr.
"""
import argparse
import json
import sys
from urllib.error import HTTPError, URLError
from urllib.request import urlopen


def check(base_url, timeout=5.0):
    """Return (healthy, message)."""
    url = base_url.rstrip("/") + "/api/health"
    try:
        with urlopen(url, timeout=timeout) as response:
            status, body = response.status, response.read(4096)
    except HTTPError as error:
        return False, f"{url} returned HTTP {error.code}"
    except (URLError, OSError) as error:
        reason = getattr(error, "reason", error)
        return False, f"{url} is not reachable ({reason})"
    if status != 200:
        return False, f"{url} returned HTTP {status}"
    try:
        payload = json.loads(body)
    except ValueError:
        return False, f"{url} did not return JSON"
    if payload != {"status": "ok"}:
        return False, f"{url} returned {payload!r}, expected {{'status': 'ok'}}"
    return True, f"Healthy: {base_url.rstrip('/')}"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("base_url", help="for example http://localhost:8000")
    parser.add_argument("--timeout", type=float, default=5.0, help="seconds (default 5)")
    parser.add_argument("--quiet", action="store_true", help="print nothing when healthy")
    args = parser.parse_args(argv)
    healthy, message = check(args.base_url, args.timeout)
    if not healthy:
        print(message, file=sys.stderr)
        return 1
    if not args.quiet:
        print(message)
    return 0


if __name__ == "__main__":
    sys.exit(main())
