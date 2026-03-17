import json
import logging
import os
import sys

from dotenv import load_dotenv

load_dotenv()


def get_required(key: str) -> str:
    val = os.getenv(key)
    if not val:
        print(f"[ERROR] 필수 환경변수 '{key}'가 설정되지 않았습니다. .env 파일을 확인하세요.", file=sys.stderr)
        sys.exit(1)
    return val


def get_optional(key: str, default: str = "") -> str:
    return os.getenv(key, default)


# Google OAuth
GOOGLE_CREDENTIALS_PATH: str = get_optional("GOOGLE_CREDENTIALS_PATH", "credentials/credentials.json")
GOOGLE_TOKEN_PATH: str = get_optional("GOOGLE_TOKEN_PATH", "credentials/token.json")

# Gmail 필터
GMAIL_LABEL: str = get_optional("GMAIL_LABEL", "INBOX")
GMAIL_QUERY: str = get_optional("GMAIL_QUERY", "is:unread has:attachment filename:xlsx")

# CMS
CMS_BASE_URL: str = ""
CMS_ENDPOINT: str = ""
CMS_API_TOKEN: str = ""
CMS_REQUIRED_FIELDS: list[str] = []

# CMS 컬럼 스키마: {cms_field: description}
# 예) {"title": "상품 제목", "price": "가격 (숫자)", "date": "등록일 ISO8601"}
CMS_COLUMN_SCHEMA: dict[str, str] = {}

# Excel 파서 선택: "gemini" | "ollama"
EXCEL_PARSER: str = get_optional("EXCEL_PARSER", "gemini")

# Gemini
GEMINI_API_KEY: str = get_optional("GEMINI_API_KEY", "")
GEMINI_MODEL: str = get_optional("GEMINI_MODEL", "gemini-2.0-flash")

# Ollama
OLLAMA_BASE_URL: str = get_optional("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL: str = get_optional("OLLAMA_MODEL", "llama3.1")

# 로깅
LOG_LEVEL: str = get_optional("LOG_LEVEL", "INFO")

logging.basicConfig(
    level=getattr(logging, LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)


def validate_cms_config() -> None:
    """CMS 관련 필수 환경변수를 검증한다."""
    global CMS_BASE_URL, CMS_ENDPOINT, CMS_API_TOKEN, CMS_REQUIRED_FIELDS
    global CMS_COLUMN_SCHEMA, EXCEL_PARSER
    global GEMINI_API_KEY, GEMINI_MODEL
    global OLLAMA_BASE_URL, OLLAMA_MODEL

    CMS_BASE_URL = get_required("CMS_BASE_URL")
    CMS_ENDPOINT = get_required("CMS_ENDPOINT")
    CMS_API_TOKEN = get_required("CMS_API_TOKEN")
    EXCEL_PARSER = get_optional("EXCEL_PARSER", "gemini")

    if EXCEL_PARSER == "gemini":
        GEMINI_API_KEY = get_required("GEMINI_API_KEY")
        GEMINI_MODEL = get_optional("GEMINI_MODEL", "gemini-2.0-flash")
    elif EXCEL_PARSER == "ollama":
        OLLAMA_BASE_URL = get_optional("OLLAMA_BASE_URL", "http://localhost:11434")
        OLLAMA_MODEL = get_required("OLLAMA_MODEL")
    else:
        print(f"[ERROR] 지원하지 않는 EXCEL_PARSER 값: '{EXCEL_PARSER}'. 'gemini' 또는 'ollama'를 사용하세요.", file=sys.stderr)
        sys.exit(1)

    raw_fields = get_optional("CMS_REQUIRED_FIELDS", "")
    CMS_REQUIRED_FIELDS = [f.strip() for f in raw_fields.split(",") if f.strip()]

    raw_schema = get_optional("CMS_COLUMN_SCHEMA", "")
    if not raw_schema:
        print(
            "[ERROR] 필수 환경변수 'CMS_COLUMN_SCHEMA'가 설정되지 않았습니다.\n"
            '  예) CMS_COLUMN_SCHEMA={"title": "상품 제목", "price": "가격 (숫자)"}',
            file=sys.stderr,
        )
        sys.exit(1)
    try:
        CMS_COLUMN_SCHEMA = json.loads(raw_schema)
    except json.JSONDecodeError as e:
        print(f"[ERROR] CMS_COLUMN_SCHEMA JSON 파싱 실패: {e}", file=sys.stderr)
        sys.exit(1)
