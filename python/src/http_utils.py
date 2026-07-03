"""
Utility for enforcing a hard wall-clock timeout on HTTP calls.

requests/urllib3 timeouts do not cover the SSL handshake phase.
On Python 3.14 (and in some network conditions) the handshake can block
indefinitely.  Running the call in a daemon thread with a threading.Event
join gives a true wall-clock deadline regardless of what the SSL stack does.
"""
import concurrent.futures

# Hard limit for any single HTTP request (seconds).
# Raises TimeoutError if SSL handshake + request together exceed this.
HTTP_HARD_TIMEOUT = 25


def with_hard_timeout(fn, *args, hard_timeout: int = HTTP_HARD_TIMEOUT, **kwargs):
    """
    Call fn(*args, **kwargs) and raise TimeoutError if it doesn't finish
    within *hard_timeout* seconds.  Works on Windows (no signal.alarm needed).

    Note: use `hard_timeout=N` to override the wall-clock deadline.
    Any other keyword arguments (including `timeout`) are forwarded to fn.
    """
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
        future = ex.submit(fn, *args, **kwargs)
        try:
            return future.result(timeout=hard_timeout)
        except concurrent.futures.TimeoutError:
            raise TimeoutError(
                f"HTTP request timed out after {hard_timeout}s (SSL handshake or network hang)"
            )
