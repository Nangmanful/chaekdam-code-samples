# 계약: 책 카드 만들기 (`POST /internal/ai/book-card`)

conversation-service의 내부 API다. **user-service만 부른다**(아키텍처 §1). 다른 내부 API와 같이 `X-Internal-Token`으로 지킨다.
**아무것도 저장하지 않는다** — 카드를 만들어 돌려줄 뿐이다(research R1).

## 요청

```json
{
  "title": "불편한 편의점",
  "author": "김호연 저",
  "publisher": "나무옆의자",
  "publishedYear": 2021,
  "isbn": "9791161571188"
}
```

| 필드 | 필수 | 규칙 |
|---|---|---|
| `title` · `author` | ✅ | 사용자의 책 행 그대로(정규화하지 않은 표기). 비면 422 |
| `publisher` · `publishedYear` · `isbn` | — | 015/YES24 서지. **같은 작품인지 가리는 데만 쓰고 카드에 넣지 않는다**(FR-006) |

- **사용자 id·책 id·대화 내용을 싣지 않는다**(FR-009). 요청 모델에 그런 필드가 없고, 모르는 필드는 무시한다

## 응답 200

```json
{ "status": "READY", "card": { …data-model.md의 카드 문서… } }
{ "status": "NOT_FOUND", "card": null }
```

| `status` | 뜻 |
|---|---|
| `READY` | 카드를 만들었다. `card`의 모든 항목은 출처 확인과 결말 거르기를 거쳤다 |
| `NOT_FOUND` | 같은 작품임을 확인하지 못했거나 남은 항목이 없다 — 다시 시도해도 같을 가능성이 높다 |
| ~~`HAS_BOOK_TEXT`~~ | **C45(2026-11-16)로 더 내지 않는다** — 원문이 있는 책도 만든다. user-service는 예전 값을 받아도 그대로 저장한다(호환) |

## 오류

| HTTP | `code` | 언제 | user-service의 처리 |
|---|---|---|---|
| 422 | `REQUEST_INVALID` | 제목·저자가 비었다 | `FAILED` (시도로 센다) |
| 502 | `AI_UPSTREAM_FAILED` | Claude 호출 실패·시간 초과·형식이 깨진 응답 | `FAILED` — 대기 뒤 다시 |
| 503 | `BOOK_CARD_DISABLED` | conversation-service의 `BOOK_CARD_ENABLED`가 꺼짐 | `FAILED` — 대기 뒤 다시 |

envelope은 다른 내부 API와 같다(컨벤션 §2).

## 만드는 순서 (research R4)

1. ~~원문 매니페스트 확인~~ (C45로 없앰)
2. 조사 — 웹 검색 도구, `max_uses` 5, 차단 목록(research R5), 출처가 붙은 문장만. 없으면 한 번 더
3. 숫자 대조
4. 묶기 + 같은 작품 확인(JSON 스키마) → `found=false`면 `NOT_FOUND`
5. 확인 — 뒷받침되지 않는 항목을 지운다
6. 결말 거르기 — 결말 칸 밖의 항목 중 결말을 드러내는 것을 결말 칸으로 옮긴다
7. 모양 맞추기 — 출처 목록을 붙이고 근거 번호를 출처 번호로 바꾼다. 항목이 없으면 `NOT_FOUND`

## 시간·동시성 (research R13)

- 호출당 상한 `BOOK_CARD_CALL_TIMEOUT_SECONDS`(기본 90) · 동시 생성 상한 `BOOK_CARD_MAX_CONCURRENCY`(기본 2) — 대화 응답의 세마포어와 따로다
- 한 번의 생성은 수십 초가 걸린다. user-service는 전용 RestClient(기본 300초)로 부른다

## 로그 (`ai_call`)

단계마다 한 줄 — `task=book_card_research|book_card_compose|book_card_check|book_card_ending`, 그리고 끝에 요약 한 줄
`book_card_built status=<READY|NOT_FOUND> statements=<n> dropped_digits=<n> removed=<n> moved=<n> searches=<n> cost_usd=<x>`.
**제목·저자·검색어·출처 URL은 남기지 않는다**(research R11).
