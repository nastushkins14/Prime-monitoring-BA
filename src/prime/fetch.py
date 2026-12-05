import logging
import time

import requests


log = logging.getLogger(__name__)

TIMEOUT = (3, 10)
ATTEMPTS = 3

HEADERS = {
    "User-Agent": "prime-monitor/0.1"
}


def get(url: str, params: dict | None = None) -> bytes:
    """Получить ответ API с ограниченным числом повторов."""

    for attempt in range(1, ATTEMPTS + 1):
        try:
            response = requests.get(
                url,
                params=params,
                headers=HEADERS,
                timeout=TIMEOUT,
            )

        except (requests.ConnectionError, requests.Timeout) as error:
            log.warning(
                "Параметры %s, попытка %d: %s",
                params,
                attempt,
                type(error).__name__,
            )

            if attempt == ATTEMPTS:
                raise

            wait = 2 ** (attempt - 1)

        else:
            status = response.status_code
            retryable = status == 429 or 500 <= status < 600

            if status >= 400:
                log.warning(
                    "Параметры %s, попытка %d: HTTP %d",
                    params,
                    attempt,
                    status,
                )

            if not retryable or attempt == ATTEMPTS:
                response.raise_for_status()
                return response.content

            retry_after = response.headers.get("Retry-After", "")

            wait = (
                int(retry_after)
                if retry_after.isdigit()
                else 2 ** (attempt - 1)
            )

        time.sleep(wait)