import logging
import time

logger = logging.getLogger(__name__)


def retry_api(operation, *, retries, fallback=None):
    """The retry budget includes fallback calls, excluding the first attempt."""
    for attempt in range(retries + 1):
        try:
            return operation()
        except Exception as exc:
            status = getattr(exc, "code", None) or getattr(exc, "status_code", None)
            if attempt == retries:
                raise
            if fallback and (status in (404, 408, 429) or isinstance(status, int) and status >= 500):
                operation, fallback = fallback, None
            elif isinstance(status, int) and 400 <= status < 500 and status not in (408, 429):
                raise
            elif fallback and attempt >= retries // 2:
                operation, fallback = fallback, None
            logger.warning("Retrying API request after %s (%d/%d)",
                           type(exc).__name__, attempt + 1, retries)
            time.sleep(min(2 ** attempt, 8))
