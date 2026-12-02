# Data Model: 104 책 카드

용어는 컨벤션 §1(2.9.0)의 `책 카드`(`bookCard`)다. 카드는 **사용자 데이터가 아니다** — 사용자 열이 없고, 사용자가 말한 내용이 들어가지
않는다(C39 ③). 서재의 책 상세 정보(`books.description` 등)와 다른 것이다.

## 테이블 `book_cards` (user-service · 마이그레이션 V50)

| 컬럼 | 형 | 규칙 |
|---|---|---|
| `id` | BIGSERIAL PK | 운영자 화면의 식별자. 로그에 남겨도 사용자와 이어지지 않는다 |
| `work_key` | VARCHAR(400) NOT NULL **UNIQUE** | 정규화한 제목 + `\|` + 정규화한 저자(research R2). 동시 처음 대화를 한 번으로 묶는 열쇠 |
| `title` | VARCHAR(255) NOT NULL | 처음 만들게 한 책의 제목 그대로 — 운영자가 읽는 표시용 |
| `author` | VARCHAR(255) NOT NULL | 같은 이유 |
| `status` | VARCHAR(20) NOT NULL | `PENDING`·`READY`·`FAILED`·`NOT_FOUND`·`HAS_BOOK_TEXT`·`REMOVED` (CHECK). `HAS_BOOK_TEXT`는 C45 전의 값이다 — 이제 생성은 이 값을 내지 않고, 남은 행은 다음 대화에서 다시 맡긴다 |
| `card` | JSONB NULL | 아래 카드 문서. `READY`일 때만 있다 — `REMOVED`·`NOT_FOUND`로 가면 지운다 |
| `revision` | INT NOT NULL DEFAULT 0 | 카드 판. 새 카드로 바꿀 때마다 1 오른다. 응답 로그 `card_rev` |
| `built_at` | TIMESTAMPTZ NULL | 지금 카드를 만든 때 |
| `attempts` | INT NOT NULL DEFAULT 0 | 자동 생성 시도 수. 운영자가 다시 만들면 0으로 돌린다 |
| `last_attempt_at` | TIMESTAMPTZ NULL | 마지막 시도를 시작한 때 — `FAILED` 재시도 대기의 기준 |
| `generating_since` | TIMESTAMPTZ NULL | 만드는 중이면 시작 시각. 끝나면 비운다. 15분 넘게 남아 있으면 죽은 작업으로 본다(research R3) |
| `last_error` | VARCHAR(100) NULL | 마지막 실패의 코드(`AI_UPSTREAM_FAILED`·`TIMEOUT` 등). 운영자용, 사용자 노출 없음 |
| `created_at` · `updated_at` | TIMESTAMPTZ NOT NULL | 컨벤션 §3 |

- **FK가 없다.** 책을 지우거나 탈퇴해도 카드는 남는다 — 다른 사용자의 같은 작품이 쓴다. 사용자와 이어진 값이 없으므로 탈퇴 cascade의 대상도 아니다
- 인덱스: `unique(work_key)` · `(status, updated_at DESC)`(운영자 목록)

### 상태 전이

```
(없음) ──처음 책 대화──▶ PENDING ──성공──▶ READY ──운영자 빼기──▶ REMOVED
                          │  │                 │  ▲                 │
                          │  └─같은 작품 확인 실패─▶ NOT_FOUND        │
                          │  └─원문 있음──▶ HAS_BOOK_TEXT          │
                          └──실패──▶ FAILED ──대기 뒤 다음 대화(시도 < 3)──▶ (다시 만드는 중)
  READY ──운영자 다시 만들기──▶ READY(만드는 중 · 지금 카드 유지) ──성공──▶ READY(revision+1)
                                                                ──실패──▶ READY(지금 카드 그대로)
  NOT_FOUND · HAS_BOOK_TEXT · REMOVED · FAILED ──운영자 다시 만들기──▶ (만드는 중) ──▶ 결과 상태
```

- 자동으로 다시 만드는 것은 `PENDING`(맡기지 못함·죽은 작업)과 `FAILED`(시도 < 상한, 대기 지남)뿐이다
- 생성 결과가 `NOT_FOUND`·`HAS_BOOK_TEXT`이면 지금 카드가 있어도 지운다 — 운영자가 다시 만든 결과가 "같은 작품이 아니다"라면 옛 카드도 믿을 수 없다

## 카드 문서 (`book_cards.card` · `/internal/ai/book-card` 응답)

출처와 상관없는 하나의 모양이다(FR-023 · research R7).

```json
{
  "schemaVersion": 1,
  "intro":      { "text": "…", "sourceRefs": [0, 2] },
  "setting":    { "text": "…", "sourceRefs": [1] },
  "characters": [ { "name": "독고", "text": "…", "sourceRefs": [3] } ],
  "plot":       [ { "part": "앞부분", "text": "…", "sourceRefs": [4] },
                  { "part": "결말",   "text": "…", "sourceRefs": [5] } ],
  "themes":     { "text": "…", "sourceRefs": [6] },
  "sources": [
    { "kind": "WEB", "url": "https://…", "title": "…" }   // 인용 조각(citedText)은 담지 않는다 — D-50 · V51이 예전 행에서 지웠다
  ],
  "build": { "model": "claude-haiku-5-5", "builtAt": "2026-11-13T…Z", "searches": 5, "costUsd": 0.031 }
}
```

| 규칙 | 근거 |
|---|---|
| `intro`·`setting`·`themes`는 없으면 `null`이다. 빈 문자열을 두지 않는다 | 지어 채우지 않는다(Edge Cases) |
| 모든 항목의 `sourceRefs`는 비지 않았고 `sources`의 번호 안에 있다 — 아니면 그 항목을 버린다 | FR-004 |
| `plot[].part`는 `앞부분`·`중간`·`뒷부분`·`결말` 중 하나. 같은 `part`가 여럿일 수 있다(결말 거르기로 옮겨 온 항목) | FR-007 · research R4 ⑥ |
| **결말·결정적 반전은 `part=결말`에만** — 다른 칸은 결말 거르기를 거쳤다 | FR-007 |
| `characters[]` 하나에 한 사람 | FR-008 |
| 출판사·출간 연도 칸이 없다 | FR-006 — 서지는 응답 때 사용자의 책 행에서 붙인다 |
| `sources[].kind`는 첫 판에 `WEB`뿐. 원문 카드는 `BOOK_TEXT`(D-51) | FR-023 |
| 항목이 하나도 없으면 카드가 아니다(`NOT_FOUND`) | research R4 ⑦ |

## 응답 근거로 보낼 때 (`ReplyRequest.bookCard`)

카드 문서에서 `sources`·`sourceRefs`·`build`를 **걷어 낸** 모양 + 판 + 사용자의 책 서지. 형식의 정본은
[contracts/reply-with-book-card.md](contracts/reply-with-book-card.md).

| 필드 | 출처 |
|---|---|
| `revision` | `book_cards.revision` |
| `intro` · `setting` · `themes` | 카드의 `text` (없으면 null) |
| `characters[]` `{name, text}` | 카드 |
| `plot[]` `{part, text}` | 카드 |
| `publisher` · `publishedYear` | **사용자의 `books` 행**(015/YES24 서지) — 없으면 null |

## 응답마다 정하는 값 (conversation-service 로그 `book_card=`)

| 값 | 언제 | 응답 |
|---|---|---|
| `off` | conversation-service 플래그가 꺼짐 | 이 기능 이전과 같은 요청(카드가 와도 무시) |
| `none` | 요청에 `bookCard`가 없음 | 이전과 같다 |
| ~~`skipped`~~ | ~~원문 매니페스트에 맞는 책~~ | C45로 없앴다 — 원문이 있는 책도 싣는다(FR-020 개정) |
| `used` | 카드를 실었다 | 카드 블록 + 규칙 |
