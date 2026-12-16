import logging
import time

import requests

logger = logging.getLogger(__name__)

MAX_RETRIES = 4
MAX_RETRY_AFTER = 60


def request(method: str, url: str, **kwargs) -> requests.Response:
    """requests.request avec reprise sur 429 (Retry-After) et erreurs 5xx passagères.
    Les transferts enchaînent des centaines de recherches : le rate-limit est fréquent"""
    kwargs.setdefault("timeout", 15)
    for attempt in range(MAX_RETRIES + 1):
        resp = requests.request(method, url, **kwargs)
        if resp.status_code != 429 and resp.status_code < 500:
            break
        if attempt == MAX_RETRIES:
            break
        try:
            wait = int(resp.headers.get("Retry-After", ""))
        except ValueError:
            wait = 2 ** attempt
        wait = min(max(wait, 1), MAX_RETRY_AFTER)
        logger.warning("%s %s -> %s, nouvel essai dans %ss", method, url, resp.status_code, wait)
        time.sleep(wait)
    resp.raise_for_status()
    return resp
