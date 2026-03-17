"""Excel 파싱 + Gemini API를 이용한 자동 헤더 탐지 및 컬럼 매핑."""

import io
import json
import logging
from typing import Any

from google import genai
from google.genai import types
import pandas as pd

import config

logger = logging.getLogger(__name__)


def _read_raw_rows(data: bytes) -> list[list[Any]]:
    """Excel bytes를 헤더 가정 없이 전체 행 리스트로 읽는다."""
    df = pd.read_excel(io.BytesIO(data), sheet_name=0, header=None)
    df.dropna(how="all", inplace=True)
    return df.values.tolist()


def _serialize_value(val: Any) -> Any:
    """pandas/numpy 타입을 JSON 직렬화 가능한 Python 기본 타입으로 변환한다."""
    if val is None:
        return None
    try:
        if pd.isna(val):
            return None
    except (TypeError, ValueError):
        pass
    if hasattr(val, "isoformat"):   # datetime, date, Timestamp
        return val.isoformat()
    if hasattr(val, "item"):        # numpy scalar
        return val.item()
    return val


def _serialize_rows(raw_rows: list[list[Any]]) -> list[list[Any]]:
    """전체 행의 각 셀 값을 JSON 직렬화 가능한 타입으로 변환한다."""
    return [[_serialize_value(cell) for cell in row] for row in raw_rows]


def _call_gemini_for_mapping(
    raw_rows: list[list[Any]],
    cms_schema: dict[str, str],
) -> dict:
    """Gemini API를 호출하여 헤더 행 인덱스와 컬럼 매핑을 반환한다.

    Returns:
        {
            "header_row": int,                        # 헤더로 판단된 행 인덱스 (0-based)
            "mapping": {header_cell: cms_field | null} # 헤더 셀 값 → CMS 필드
        }
    """
    schema_text = "\n".join(
        f'  - "{field}": {desc}' for field, desc in cms_schema.items()
    )
    rows_text = json.dumps(_serialize_rows(raw_rows), ensure_ascii=False, indent=2, default=str)

    prompt = f"""아래는 Excel 파일의 전체 데이터입니다 (행 인덱스는 0부터 시작).
헤더 행을 직접 찾아내고, 각 헤더 셀을 CMS 필드에 매핑해 주세요.

## Excel 전체 데이터 (행 인덱스 0부터)
{rows_text}

## CMS 필드 스키마
{schema_text}

## 규칙
- 어느 행이 헤더인지 데이터 내용을 보고 판단하세요. 반드시 첫 행이 헤더가 아닐 수 있습니다.
- 헤더 셀 값을 key로, 가장 적합한 CMS 필드명을 value로 매핑하세요.
- 적합한 CMS 필드가 없는 헤더 셀은 null로 표시하세요.
- 동일한 CMS 필드에 여러 헤더 셀을 매핑하지 마세요 (1:1 매핑).
- 응답은 반드시 아래 JSON 형식만 출력하세요. 설명 없이 JSON만.

## 응답 형식
{{
  "header_row": <헤더 행의 0-based 인덱스 (정수)>,
  "mapping": {{
    "<헤더 셀 값>": "<cms_field 또는 null>",
    ...
  }},
  "reasoning": "<헤더 탐지 및 매핑 근거 (한국어 1~2문장)>"
}}"""

    logger.debug(f"Gemini에 전달되는 프롬프트:\n{prompt}")
    
    client = genai.Client(api_key=config.GEMINI_API_KEY)
    response = client.models.generate_content(
        model=config.GEMINI_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            max_output_tokens=2048,
            temperature=0.0,
        ),
    )
    raw = response.text.strip()
    logger.debug(f"Gemini 응답:\n{raw}")

    # ```json ... ``` 블록 대응
    if "```" in raw:
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]

    parsed = json.loads(raw)
    logger.info(
        f"Gemini 결과 — header_row={parsed.get('header_row')}, "
        f"reasoning={parsed.get('reasoning')}"
    )
    return parsed


def _apply_mapping(
    raw_rows: list[list[Any]],
    header_row: int,
    mapping: dict[str, str | None],
) -> list[dict]:
    """헤더 행과 매핑을 기반으로 데이터 행을 CMS 필드 기준 dict 리스트로 변환한다."""
    header_cells = raw_rows[header_row]

    # 열 인덱스 → cms_field 매핑 구성 (None이거나 매핑 없는 열은 제외)
    col_to_field: dict[int, str] = {}
    for col_idx, cell in enumerate(header_cells):
        cell_str = str(cell).strip() if cell is not None else ""
        cms_field = mapping.get(cell_str) or mapping.get(cell)
        if cms_field:
            col_to_field[col_idx] = cms_field

    results: list[dict] = []
    for row in raw_rows[header_row + 1:]:
        # 완전히 빈 행 스킵
        if all(_serialize_value(cell) is None for cell in row):
            continue
        item = {
            field: _serialize_value(row[col_idx])
            for col_idx, field in col_to_field.items()
            if col_idx < len(row)
        }
        if item:
            results.append(item)

    logger.info(f"매핑 적용 결과: {results}") 
    return results


def parse_excel(data: bytes) -> list[dict]:
    """Excel bytes를 파싱하여 CMS 필드 기준 행 데이터 리스트를 반환한다.

    1. pandas로 헤더 가정 없이 전체 데이터 읽기
    2. Gemini API로 헤더 행 탐지 + 컬럼 매핑
    3. 매핑 결과를 적용하여 CMS 필드 기준 dict 리스트 반환
    """
    raw_rows = _read_raw_rows(data)
    if not raw_rows:
        logger.warning("Excel 파일이 비어 있습니다.")
        return []

    logger.info(f"전체 {len(raw_rows)}행 읽기 완료")

    cms_schema = config.CMS_COLUMN_SCHEMA
    if not cms_schema:
        raise ValueError(
            "CMS_COLUMN_SCHEMA가 설정되지 않았습니다. "
            ".env에 JSON 형식으로 CMS 필드를 정의하세요.\n"
            '예) CMS_COLUMN_SCHEMA={"title": "상품 제목", "price": "가격"}'
        )

    gemini_result = _call_gemini_for_mapping(raw_rows, cms_schema)
    header_row: int = int(gemini_result.get("header_row", 0))
    mapping: dict[str, str | None] = gemini_result.get("mapping", {})

    logger.info(f"헤더 행 인덱스: {header_row}")
    logger.info("컬럼 매핑 결과:")
    for header_cell, cms_field in mapping.items():
        logger.info(f"  '{header_cell}' → '{cms_field}'")

    results = _apply_mapping(raw_rows, header_row, mapping)
    logger.info(f"파싱 완료: {len(results)}행")
    return results
