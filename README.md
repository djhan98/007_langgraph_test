# Gmail → CMS LangGraph Agent

Gmail에서 Excel 첨부파일을 읽어 CMS REST API에 자동 등록하는 CLI 에이전트입니다.

## 아키텍처

```
[START]
   │
   ▼
[fetch_email] ──── (failed) ────────────────┐
   │                                        │
   ▼                                        │
[parse_attachments]                         │
   │                                        │
   ▼                                        │
[validate_data] ── (empty/failed) ──────────┤
   │                                        │
   ▼                                        │
[register_to_cms]                           │
   │                                        ▼
   └──────────────────────────────► [summarize]
                                        │
                                        ▼
                                      [END]
```

---

## 초기 설정

### 1. 의존성 설치

```bash
pip install -r requirements.txt
```

### 2. Google Cloud Console 설정

1. [Google Cloud Console](https://console.cloud.google.com/) 접속
2. 새 프로젝트 생성 또는 기존 프로젝트 선택
3. **API 및 서비스 → 라이브러리** 에서 **Gmail API** 활성화
4. **API 및 서비스 → 사용자 인증 정보** 에서 **OAuth 클라이언트 ID** 생성
   - 애플리케이션 유형: **데스크톱 앱**
5. 생성된 클라이언트 ID의 JSON 파일을 다운로드
6. 다운로드한 파일을 `credentials/credentials.json`으로 저장

> **주의**: `credentials/credentials.json`과 `credentials/token.json`은 절대 git에 커밋하지 마세요.

### 3. 환경변수 설정

```bash
cp .env.example .env
```

`.env` 파일을 열어 실제 값으로 수정합니다:

```dotenv
CMS_BASE_URL=https://your-cms.example.com
CMS_ENDPOINT=/api/items
CMS_API_TOKEN=your_actual_token
CMS_REQUIRED_FIELDS=title,date
```

### 4. 최초 실행 (OAuth 인증)

```bash
python main.py --list
```

최초 실행 시 브라우저가 열리며 Google 계정 인증을 요청합니다. 인증 완료 후 `credentials/token.json`이 생성되며, 이후 실행에서는 자동으로 사용됩니다.

---

## 사용법

```bash
# 미읽음 메일 목록 확인 (최근 10개)
python main.py --list

# 읽지 않은 최신 메일 1개 처리
python main.py

# 특정 메시지 ID 처리
python main.py --email-id <MESSAGE_ID>

# 미읽음 최신 N개 순차 처리
python main.py --limit 5
```

### Exit Code

| 코드 | 의미 |
|------|------|
| `0`  | 모든 항목 성공 |
| `1`  | 1건 이상 실패 또는 오류 |

---

## Excel 파일 형식

- 첫 번째 시트 기준으로 파싱
- **1행**: 컬럼 헤더 (자동으로 소문자 + 공백→언더스코어 변환)
- **2행~**: 데이터 행
- 빈 행은 자동으로 스킵
- 날짜 셀은 ISO 8601 형식(`YYYY-MM-DDTHH:MM:SS`)으로 변환

예시:

| title     | date       | category |
|-----------|------------|----------|
| 상품 A   | 2024-01-15 | 전자제품  |
| 상품 B   | 2024-01-16 | 의류      |

---

## 환경변수 전체 목록

| 변수 | 필수 | 기본값 | 설명 |
|------|------|--------|------|
| `GOOGLE_CREDENTIALS_PATH` | | `credentials/credentials.json` | OAuth 클라이언트 JSON 경로 |
| `GOOGLE_TOKEN_PATH` | | `credentials/token.json` | 토큰 저장 경로 |
| `GMAIL_LABEL` | | `INBOX` | 검색할 Gmail 레이블 |
| `GMAIL_QUERY` | | `is:unread has:attachment filename:xlsx` | Gmail 검색 쿼리 |
| `CMS_BASE_URL` | ✓ | - | CMS 서버 기본 URL |
| `CMS_ENDPOINT` | ✓ | - | CMS 등록 엔드포인트 경로 |
| `CMS_API_TOKEN` | ✓ | - | CMS Bearer 토큰 |
| `CMS_REQUIRED_FIELDS` | | - | 필수 필드 (콤마 구분) |
| `LOG_LEVEL` | | `INFO` | 로그 레벨 (DEBUG/INFO/WARNING/ERROR) |
