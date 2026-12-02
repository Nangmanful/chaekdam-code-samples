# Data Model: 103 책 원문 근거

**DB를 쓰지 않는다.** 모든 것은 레포의 파일(원문·매니페스트)과 서버 볼륨의 파일(색인)이다. user-service의 테이블은 바뀌지
않는다. 용어는 컨벤션 §1(2.8.0)의 `책 원문`(`bookText`)·`원문 대목`(`bookPassage`)이다.

## 책 원문 (`bookText`) — 레포의 매니페스트 한 항목

`services/conversation-service/book_texts/manifest.json`의 `bookTexts[]`. 형식의 정본은 [contracts/book-text-manifest.md](contracts/book-text-manifest.md).

| 필드 | 뜻 | 규칙 |
|---|---|---|
| `id` | 원문 식별자 (`unsu` 등) | 소문자·숫자·하이픈. 한번 정하면 바꾸지 않는다. 로그에 남기지 않는다(R11) |
| `title` | 작품 제목 | 잇기 비교의 기준값(R1) |
| `author` | 저자 | 잇기 비교의 기준값 |
| `aliases` | 같은 작품의 다른 표기 `[{title, author}]` | 운영자가 더한다. 비우면 기준값만 |
| `file` | 원문 파일 경로(매니페스트 기준 상대) | UTF-8, 줄바꿈 `\n` |
| `source` | 출처 `{name, url, fetchedAt}` | 예: 위키문헌 |
| `copyright` | 저작권 판단 `{basis, authorDiedYear, checkedBy, checkedAt}` | **없으면 배치가 그 원문을 건너뛴다**(FR-017) |
| `chapters` | 장 경계(선택) — 장 제목 줄의 목록 | 장편의 예상 질문 맥락(R8) |

- 잇기: 요청의 `book`을 정규화(R1)한 값이 `title`+`author` 또는 `aliases` 중 하나와 **둘 다** 같을 때만 잇는다. 두 원문에
  동시에 맞으면 **잇지 않는다**(애매함 — FR-015).

## 원문 대목 (`bookPassage`) — 색인 안의 한 노드

| 필드 | 뜻 |
|---|---|
| `order` | 원문 안의 순서(0부터) |
| `text` | 대목 원문 그대로 |
| `position` | `앞부분` · `중간` · `뒷부분` — 원문 길이 기준 3등분. 근거 블록 제목에 붙는다(FR-010 · US4) |
| `chapter` | 장 이름(있으면) |
| `questions` | 예상 질문 3개 — **색인에만 쓰고 응답 근거로 넘기지 않는다** |

- 대화 전문·user-service에 저장되지 않는다(FR-021).

## 색인 판 (`index build`) — 서버 볼륨

```
/data/book-text/
├── models/<embedModelId>/          # 임베딩 모델 파일 (배치가 받는다)
├── index/<buildId>/<bookTextId>/   # LlamaIndex 저장 결과 (docstore·vector store)
├── index/<buildId>/build.json      # 이 판의 빌드 정보
└── index/current.json              # 지금 쓰는 판 — 이름 바꾸기로만 바뀐다
```

`build.json` / `current.json`:

| 필드 | 뜻 |
|---|---|
| `buildId` | `YYYYMMDDHHMMSS-<원문 해시 앞 8자>` |
| `manifestHash` | 매니페스트 + 원문 파일 해시 — 같으면 배치가 아무것도 하지 않는다 |
| `embedModel` | 모델 id와 판(revision) — 대화 서비스의 설정과 다르면 원문 근거를 끈다(R9) |
| `questionModel` | 예상 질문을 만든 모델 |
| `chunking` | `{size, overlap}` |
| `bookTexts` | 이 판에 든 원문 id 목록과 각 대목 수 · 예상 질문을 못 받아 원문만으로 색인한 대목 수 |
| `createdAt` | 만든 시각 |

## 상태 (대화 서비스가 응답마다 정하는 값 — 로그 `book_text=`)

| 값 | 언제 | 응답 |
|---|---|---|
| `off` | 플래그가 꺼짐 | 이 기능 이전과 같은 요청 |
| `none` | 이 책과 이어진 원문이 없음(잇기 실패·애매함 포함) | 이전과 같다 |
| `unavailable` | 판 없음 · 모델 불일치 · 불러오기/검색 실패 · 시간 초과 | 이전과 같다(FR-014) |
| `used` | 대목을 실었다 | 근거 블록 + 규칙 |

- 전이는 없다 — 요청마다 새로 정한다. `current.json`이 바뀌면 다음 요청부터 새 판이다.
