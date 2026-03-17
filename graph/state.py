from typing import TypedDict


class AgentState(TypedDict):
    email_id: str | None
    email_subject: str | None
    email_body: str | None
    attachments: list[dict]       # [{"filename": str, "data": bytes}]
    extracted_json: list[dict]    # Excel에서 추출된 행 데이터 리스트
    cms_results: list[dict]       # CMS API 응답 결과 리스트
    errors: list[str]             # 각 단계에서 발생한 에러 메시지
    status: str                   # "fetching" | "parsing" | "registering" | "done" | "failed"
