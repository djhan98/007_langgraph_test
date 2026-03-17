import logging
import types as builtin_types

import config
from graph.state import AgentState
from services import cms_service, gmail_service

logger = logging.getLogger(__name__)


def _get_excel_parser() -> builtin_types.ModuleType:
    """설정(EXCEL_PARSER)에 따라 Excel 파서 모듈을 반환한다."""
    if config.EXCEL_PARSER == "ollama":
        from services import excel_parser_ollama
        logger.info("Excel 파서: Ollama (로컬)")
        return excel_parser_ollama
    from services import excel_parser
    logger.info("Excel 파서: Gemini API")
    return excel_parser


def fetch_email(state: AgentState) -> AgentState:
    """Gmail에서 이메일 본문 및 첨부파일을 가져온다."""
    logger.info(f"[fetch_email] email_id={state.get('email_id')}")
    state["status"] = "fetching"

    try:
        service = gmail_service.get_service()
        message_id = state["email_id"]
        if not message_id:
            raise ValueError("email_id가 설정되지 않았습니다.")

        message = gmail_service.fetch_message(service, message_id)
        payload = message.get("payload", {})

        # 제목 추출
        headers = payload.get("headers", [])
        subject = next((h["value"] for h in headers if h["name"].lower() == "subject"), "")
        state["email_subject"] = subject

        # 본문 추출
        state["email_body"] = gmail_service.extract_body(payload)

        # 첨부파일 추출 (.xlsx만)
        attachments = gmail_service.extract_attachments(service, message_id, payload)
        state["attachments"] = attachments
        logger.info(f"첨부파일 {len(attachments)}개 추출 완료")

    except Exception as e:
        msg = f"[fetch_email] 오류: {e}"
        logger.error(msg)
        state["errors"] = state.get("errors", []) + [msg]
        state["status"] = "failed"

    return state


def parse_attachments(state: AgentState) -> AgentState:
    """첨부파일 Excel을 파싱하여 extracted_json에 저장한다."""
    logger.info("[parse_attachments] 시작")
    state["status"] = "parsing"

    extracted: list[dict] = []

    try:
        attachments = state.get("attachments", [])
        if not attachments:
            raise ValueError("처리할 .xlsx 첨부파일이 없습니다.")

        parser = _get_excel_parser()
        for att in attachments:
            filename = att["filename"]
            logger.info(f"파싱 중: {filename}")
            try:
                rows = parser.parse_excel(att["data"])
                extracted.extend(rows)
                logger.info(f"  → {len(rows)}행 추출")
            except Exception as e:
                msg = f"[parse_attachments] '{filename}' 파싱 오류: {e}"
                logger.error(msg)
                state["errors"] = state.get("errors", []) + [msg]

        state["extracted_json"] = extracted

    except Exception as e:
        msg = f"[parse_attachments] 오류: {e}"
        logger.error(msg)
        state["errors"] = state.get("errors", []) + [msg]
        if not extracted:
            state["status"] = "failed"

    return state


def validate_data(state: AgentState) -> AgentState:
    """추출된 데이터의 필수 필드를 검증한다."""
    logger.info("[validate_data] 시작")

    extracted = state.get("extracted_json", [])
    if not extracted:
        msg = "[validate_data] 추출된 데이터가 없습니다."
        logger.error(msg)
        state["errors"] = state.get("errors", []) + [msg]
        state["status"] = "failed"
        return state

    required_fields = config.CMS_REQUIRED_FIELDS
    if not required_fields:
        logger.info("필수 필드 검증 없음 (CMS_REQUIRED_FIELDS 미설정)")
        return state

    valid_items: list[dict] = []
    for idx, item in enumerate(extracted):
        missing = [f for f in required_fields if f not in item or item[f] is None]
        if missing:
            msg = f"[validate_data] 행 {idx + 1}: 필수 필드 누락 {missing} → 제외"
            logger.warning(msg)
            state["errors"] = state.get("errors", []) + [msg]
        else:
            valid_items.append(item)

    state["extracted_json"] = valid_items
    logger.info(f"검증 완료: {len(valid_items)}/{len(extracted)}개 유효")

    if not valid_items:
        state["status"] = "failed"

    return state


def register_to_cms(state: AgentState) -> AgentState:
    """CMS REST API에 각 항목을 등록한다."""
    logger.info("[register_to_cms] 시작")
    state["status"] = "registering"

    items = state.get("extracted_json", [])
    results: list[dict] = []
    success_count = 0

    for idx, item in enumerate(items):
        logger.info(f"  [{idx + 1}/{len(items)}] 등록 중...")
        result = cms_service.register_item(item)
        results.append(result)
        if result["success"]:
            success_count += 1
        else:
            msg = f"[register_to_cms] 행 {idx + 1} 등록 실패: {result['error']}"
            state["errors"] = state.get("errors", []) + [msg]

    state["cms_results"] = results

    if success_count == 0 and items:
        state["status"] = "failed"

    return state


def summarize(state: AgentState) -> AgentState:
    """처리 결과를 터미널에 출력한다."""
    cms_results = state.get("cms_results", [])
    errors = state.get("errors", [])

    success_count = sum(1 for r in cms_results if r.get("success"))
    fail_count = len(cms_results) - success_count

    print("\n" + "=" * 50)
    print("처리 결과 요약")
    print("=" * 50)
    print(f"제목     : {state.get('email_subject', 'N/A')}")
    print(f"성공     : {success_count}건")
    print(f"실패     : {fail_count}건")

    if cms_results:
        print("\n[CMS 등록 결과]")
        for i, r in enumerate(cms_results, start=1):
            status_mark = "✓" if r.get("success") else "✗"
            print(f"  {status_mark} [{i}] status={r.get('status_code')}  response={r.get('response')}")

    if errors:
        print(f"\n[에러 목록] ({len(errors)}건)")
        for err in errors:
            print(f"  - {err}")

    print("=" * 50 + "\n")

    state["status"] = "done"
    return state
