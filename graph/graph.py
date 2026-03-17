from langgraph.graph import END, StateGraph

from graph.nodes import (
    fetch_email,
    parse_attachments,
    register_to_cms,
    summarize,
    validate_data,
)
from graph.state import AgentState


def _is_failed(state: AgentState) -> str:
    """status가 'failed'이면 summarize로, 아니면 다음 노드로 라우팅."""
    return "summarize" if state.get("status") == "failed" else "continue"


def _after_validate(state: AgentState) -> str:
    """validate_data 이후 라우팅: 데이터가 없거나 failed면 summarize."""
    if state.get("status") == "failed" or not state.get("extracted_json"):
        return "summarize"
    return "continue"


def build_graph() -> StateGraph:
    graph = StateGraph(AgentState)

    # 노드 등록
    graph.add_node("fetch_email", fetch_email)
    graph.add_node("parse_attachments", parse_attachments)
    graph.add_node("validate_data", validate_data)
    graph.add_node("register_to_cms", register_to_cms)
    graph.add_node("summarize", summarize)

    # 시작점
    graph.set_entry_point("fetch_email")

    # fetch_email → (failed → summarize | continue → parse_attachments)
    graph.add_conditional_edges(
        "fetch_email",
        _is_failed,
        {"summarize": "summarize", "continue": "parse_attachments"},
    )

    # parse_attachments → validate_data (실패는 validate_data에서 처리)
    graph.add_edge("parse_attachments", "validate_data")

    # validate_data → (failed/empty → summarize | continue → register_to_cms)
    graph.add_conditional_edges(
        "validate_data",
        _after_validate,
        {"summarize": "summarize", "continue": "register_to_cms"},
    )

    # register_to_cms → summarize
    graph.add_edge("register_to_cms", "summarize")

    # summarize → END
    graph.add_edge("summarize", END)

    return graph.compile()
