#!/usr/bin/env python3
"""Gmail → CMS LangGraph Agent CLI 진입점."""

import argparse
import json
import logging
import sys

import config

logger = logging.getLogger(__name__)


def _print_message_list(messages: list[dict], service) -> None:
    """메일 목록을 터미널에 출력한다."""
    from services import gmail_service

    print(f"\n미읽음 메일 목록 ({len(messages)}건):")
    print("-" * 60)
    for msg in messages:
        msg_id = msg["id"]
        try:
            detail = gmail_service.fetch_message(service, msg_id)
            headers = detail.get("payload", {}).get("headers", [])
            subject = next((h["value"] for h in headers if h["name"].lower() == "subject"), "(제목 없음)")
            from_addr = next((h["value"] for h in headers if h["name"].lower() == "from"), "")
            date_val = next((h["value"] for h in headers if h["name"].lower() == "date"), "")
            print(f"  ID     : {msg_id}")
            print(f"  제목   : {subject}")
            print(f"  보낸이 : {from_addr}")
            print(f"  날짜   : {date_val}")
            print("-" * 60)
        except Exception as e:
            print(f"  ID={msg_id} 조회 실패: {e}")


def _run_agent(email_id: str) -> int:
    """단일 이메일에 대해 LangGraph 에이전트를 실행한다. 반환값: exit code."""
    from graph.graph import build_graph
    from graph.state import AgentState

    initial_state: AgentState = {
        "email_id": email_id,
        "email_subject": None,
        "email_body": None,
        "attachments": [],
        "extracted_json": [],
        "cms_results": [],
        "errors": [],
        "status": "fetching",
    }

    app = build_graph()
    final_state: AgentState = app.invoke(initial_state)

    status = final_state.get("status", "unknown")
    if status == "done":
        # 성공이어도 일부 실패가 있으면 exit 1
        failed_results = [r for r in final_state.get("cms_results", []) if not r.get("success")]
        return 1 if failed_results else 0
    return 1


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Gmail Excel 첨부파일을 읽어 CMS에 등록하는 LangGraph 에이전트"
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--email-id", metavar="MESSAGE_ID", help="특정 Gmail 메시지 ID 처리")
    group.add_argument("--list", action="store_true", help="최근 미읽음 메일 10개 목록 출력")
    group.add_argument("--limit", type=int, metavar="N", help="미읽음 최신 N개 순차 처리")

    args = parser.parse_args()

    # CMS 설정 검증 (--list는 불필요)
    if not args.list:
        config.validate_cms_config()

    from services import gmail_service

    service = gmail_service.get_service()

    # --list
    if args.list:
        messages = gmail_service.list_unread_messages(service, max_results=10)
        if not messages:
            print("미읽음 메일이 없습니다.")
        else:
            _print_message_list(messages, service)
        sys.exit(0)

    # --limit N
    if args.limit is not None:
        messages = gmail_service.list_unread_messages(service, max_results=args.limit)
        if not messages:
            print("처리할 미읽음 메일이 없습니다.")
            sys.exit(0)
        exit_code = 0
        for msg in messages:
            code = _run_agent(msg["id"])
            if code != 0:
                exit_code = 1
        sys.exit(exit_code)

    # --email-id <id>
    if args.email_id:
        sys.exit(_run_agent(args.email_id))

    # 기본: 최신 미읽음 1개 처리
    messages = gmail_service.list_unread_messages(service, max_results=1)
    if not messages:
        print("처리할 미읽음 메일이 없습니다.")
        sys.exit(0)
    sys.exit(_run_agent(messages[0]["id"]))


if __name__ == "__main__":
    main()
