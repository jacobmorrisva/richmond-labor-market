"""Shared HTTP helper used by both the LAUS and QCEW fetchers."""

import time

import requests


def request_with_retry(method: str, url: str, max_retries: int = 3, backoff_seconds: int = 2, **kwargs):
    """Thin wrapper around requests that retries transient failures (timeouts,
    connection errors, 5xx responses) with linear backoff. A bare request would
    kill the whole pipeline over a single BLS server blip; 4xx responses are
    returned as-is (not retried) since those indicate a real problem with the
    request itself, not a temporary one.
    """
    last_error = None
    for attempt in range(1, max_retries + 1):
        try:
            response = requests.request(method, url, timeout=30, **kwargs)
            if response.status_code >= 500:
                raise requests.HTTPError(f"{response.status_code} server error from {url}", response=response)
            return response
        except (requests.ConnectionError, requests.Timeout, requests.HTTPError) as exc:
            last_error = exc
            if attempt == max_retries:
                break
            wait = backoff_seconds * attempt
            print(f"  Request failed ({exc}), retrying in {wait}s... (attempt {attempt}/{max_retries})")
            time.sleep(wait)
    raise last_error
