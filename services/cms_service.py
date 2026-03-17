import logging
import time

import httpx

import config

logger = logging.getLogger(__name__)

_TIMEOUT = 30.0
_MAX_RETRIES = 3


def register_item(item: dict) -> dict:
    """CMS REST API에 아이템을 등록한다.

    Returns:
        {
            "success": bool,
            "status_code": int,
            "response": dict,
            "error": str | None,
        }
    """
    url = config.CMS_BASE_URL.rstrip("/") + "/" + config.CMS_ENDPOINT.lstrip("/")
    headers = {
        "Authorization": f"Bearer {config.CMS_API_TOKEN}",
        "Content-Type": "application/json",
    }
    body = {"data": item}

    last_error: str | None = None
    last_status: int = 0
    last_response: dict = {}

    for attempt in range(1, _MAX_RETRIES + 1):
        try:
            with httpx.Client(timeout=_TIMEOUT) as client:
                resp = client.post(url, headers=headers, json=body)
                last_status = resp.status_code

                try:
                    last_response = resp.json()
                except Exception:
                    last_response = {"raw": resp.text}

                if resp.is_success:
                    logger.info(f"CMS 등록 성공 (status={last_status})")
                    return {
                        "success": True,
                        "status_code": last_status,
                        "response": last_response,
                        "error": None,
                    }

                # 4xx: 재시도 불필요
                if 400 <= last_status < 500:
                    last_error = f"클라이언트 오류 {last_status}: {last_response}"
                    logger.error(last_error)
                    break

                # 5xx: 재시도
                last_error = f"서버 오류 {last_status}: {last_response}"
                logger.warning(f"[시도 {attempt}/{_MAX_RETRIES}] {last_error}")

        except httpx.TimeoutException as e:
            last_error = f"타임아웃: {e}"
            logger.warning(f"[시도 {attempt}/{_MAX_RETRIES}] {last_error}")
        except httpx.RequestError as e:
            last_error = f"요청 오류: {e}"
            logger.warning(f"[시도 {attempt}/{_MAX_RETRIES}] {last_error}")

        if attempt < _MAX_RETRIES:
            wait = 2 ** attempt
            logger.info(f"{wait}초 후 재시도...")
            time.sleep(wait)

    return {
        "success": False,
        "status_code": last_status,
        "response": last_response,
        "error": last_error,
    }
