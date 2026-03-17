import base64
import logging
import os
from email import message_from_bytes

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

import config

logger = logging.getLogger(__name__)

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]


def get_service():
    """Gmail API 서비스 객체를 반환한다. 토큰이 없거나 만료된 경우 OAuth 플로우를 실행한다."""
    creds: Credentials | None = None

    if os.path.exists(config.GOOGLE_TOKEN_PATH):
        creds = Credentials.from_authorized_user_file(config.GOOGLE_TOKEN_PATH, SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            logger.info("토큰 갱신 중...")
            creds.refresh(Request())
        else:
            logger.info("OAuth 인증 플로우를 시작합니다. 브라우저가 열립니다.")
            flow = InstalledAppFlow.from_client_secrets_file(config.GOOGLE_CREDENTIALS_PATH, SCOPES)
            creds = flow.run_local_server(port=0)

        os.makedirs(os.path.dirname(config.GOOGLE_TOKEN_PATH), exist_ok=True)
        with open(config.GOOGLE_TOKEN_PATH, "w") as f:
            f.write(creds.to_json())
        logger.info(f"토큰 저장 완료: {config.GOOGLE_TOKEN_PATH}")

    return build("gmail", "v1", credentials=creds)


def fetch_message(service, message_id: str) -> dict:
    """특정 메시지 ID의 전체 payload를 반환한다."""
    try:
        message = service.users().messages().get(
            userId="me",
            id=message_id,
            format="full",
        ).execute()
        return message
    except HttpError as e:
        logger.error(f"메시지 조회 실패 (id={message_id}): {e}")
        raise


def _decode_base64(data: str) -> bytes:
    """URL-safe base64 디코딩."""
    padded = data + "=" * (4 - len(data) % 4)
    return base64.urlsafe_b64decode(padded)


def extract_body(payload: dict) -> str:
    """이메일 payload에서 본문 텍스트를 추출한다. plain text 우선, 없으면 html에서 태그 제거."""
    def _find_part(parts: list[dict], mime: str) -> str | None:
        for part in parts:
            if part.get("mimeType") == mime:
                data = part.get("body", {}).get("data", "")
                if data:
                    return _decode_base64(data).decode("utf-8", errors="replace")
            sub_parts = part.get("parts", [])
            if sub_parts:
                result = _find_part(sub_parts, mime)
                if result:
                    return result
        return None

    parts = payload.get("parts", [])

    if not parts:
        # 단일 파트 메시지
        data = payload.get("body", {}).get("data", "")
        return _decode_base64(data).decode("utf-8", errors="replace") if data else ""

    # plain text 우선
    plain = _find_part(parts, "text/plain")
    if plain:
        return plain

    # HTML fallback: 태그 제거
    html = _find_part(parts, "text/html")
    if html:
        import re
        return re.sub(r"<[^>]+>", "", html)

    return ""


def extract_attachments(service, message_id: str, payload: dict) -> list[dict]:
    """첨부파일 목록을 반환한다. .xlsx 파일만 필터링."""
    results: list[dict] = []

    def _walk(parts: list[dict]) -> None:
        for part in parts:
            filename = part.get("filename", "")
            if filename.lower().endswith(".xlsx"):
                body = part.get("body", {})
                attachment_id = body.get("attachmentId")
                if attachment_id:
                    try:
                        attachment = service.users().messages().attachments().get(
                            userId="me",
                            messageId=message_id,
                            id=attachment_id,
                        ).execute()
                        data = _decode_base64(attachment["data"])
                        results.append({"filename": filename, "data": data})
                        logger.info(f"첨부파일 다운로드 완료: {filename} ({len(data)} bytes)")
                    except HttpError as e:
                        logger.error(f"첨부파일 다운로드 실패 ({filename}): {e}")
                else:
                    # 인라인 첨부
                    raw = body.get("data", "")
                    if raw:
                        data = _decode_base64(raw)
                        results.append({"filename": filename, "data": data})

            sub_parts = part.get("parts", [])
            if sub_parts:
                _walk(sub_parts)

    parts = payload.get("parts", [])
    if parts:
        _walk(parts)

    return results


def list_unread_messages(service, max_results: int = 10) -> list[dict]:
    """미읽음 Excel 첨부파일 포함 메일 목록을 반환한다."""
    try:
        response = service.users().messages().list(
            userId="me",
            q=config.GMAIL_QUERY,
            maxResults=max_results,
            labelIds=[config.GMAIL_LABEL] if config.GMAIL_LABEL else None,
        ).execute()
        messages = response.get("messages", [])
        return messages
    except HttpError as e:
        logger.error(f"메일 목록 조회 실패: {e}")
        raise
