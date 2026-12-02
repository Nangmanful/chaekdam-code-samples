# 계약: 원문 색인 배치 (`book-text-indexer`)

conversation-service와 **같은 이미지**를 다른 명령으로 돌리는 일회성 컨테이너다(research R4).

## 실행

```text
python -m app.book_text.indexer            # 매니페스트가 바뀌었으면 새 판을 만든다
python -m app.book_text.indexer --check    # 아무것도 쓰지 않고 할 일만 출력
python -m app.book_text.indexer --force    # 해시가 같아도 다시 만든다 (예상 질문 모델을 바꿨을 때)
python -m app.book_text.indexer --stored-only  # Claude를 부르지 않는다 — 레포에 질문이 없는 대목이 있으면 실패(끝 코드 1)
python -m app.book_text.indexer --stored-only --shard 2/6 --out DIR  # 원문 크기로 나눈 6묶음 중 하나만 DIR에(CI)
python -m app.book_text.indexer --merge DIR0 DIR1 ...  # 묶음을 한 판으로 — 재료가 다르거나 원문이 빠지면 실패
python -m app.book_text.indexer --stored-only --only unsu,memil  # 몇 권만 담은 부분 판(`partial: true`) — 빠른 확인용
```

- **어디서 도나 (2026-11-13 바뀜)**: GitHub 러너에서 `--stored-only`로 돈다(`.github/workflows/book-text-index.yml`). 결과 데이터
  디렉터리를 이미지(`infra/book-text-index/Dockerfile`, ECR `book-text-<키>`)로 올리고, 서버는 `infra/install-book-text-index.sh`로
  볼륨에 옮기기만 한다 — 판 교체 규칙(판 디렉터리 먼저, `current.json`은 이름 바꾸기)은 아래와 같다. 배포는 배치를 돌리지 않는다
- compose 서비스 `book-text-indexer`, `profiles: [batch]`는 서버 안에서 `--check`로 상태를 볼 때 쓴다
- 볼륨 `book-text-index`를 `/data/book-text`에 **쓰기**로 마운트한다(대화 서비스는 같은 볼륨을 읽기 전용으로)
- 환경변수: `ANTHROPIC_API_KEY`(예상 질문) · `BOOK_TEXT_QUESTION_MODEL`(기본 `claude-haiku-5-5`) · `BOOK_TEXT_EMBED_MODEL`
  (기본 `intfloat/multilingual-e5-small`)
- 자원: CPU 0.5개 · 메모리 상한(값은 T030 실측 뒤) — 같은 서버의 대화 서비스를 밀어내지 않게

## 하는 일

1. 매니페스트 + 원문 파일의 해시를 `current.json`의 `manifestHash`와 비교한다. 같고 `--force`가 아니면 **0으로 끝낸다**
2. 임베딩 모델 파일이 볼륨에 없으면 받는다
3. 저작권 정보가 없는 원문은 건너뛴다(경고). 같은 `id`가 둘이면 **실패로 끝낸다**
4. 원문마다: 대목 나누기 → 예상 질문(20개 묶음, research R8) → 원문 + 예상 질문을 합쳐 임베딩·BM25 색인 → `index/<buildId>/<id>/`에 저장
   - 원문이 바뀌지 않았고 **예상 질문 모델·대목 규칙도 같으면 직전 판의 그 원문 색인을 복사해** Claude를 다시 부르지 않는다
5. `build.json`을 쓰고, **`current.json`을 임시 파일 → 이름 바꾸기로 바꾼다**
6. 직전 판 하나만 남기고 그보다 오래된 판을 지운다(대화 서비스가 막 바뀐 판을 읽는 중일 수 있어 하나는 남긴다)

## 끝나는 코드

| 코드 | 뜻 | 배포는 |
|---|---|---|
| 0 | 새 판을 만들었거나 할 일이 없었다 | 이어간다 |
| 1 | 실패 — `current.json`은 그대로(직전 판 유지) | **이어간다**(로그만 남긴다 — FR-014) |

## 비용 기록

배치는 원문별 Claude 사용량(입력·캐시 쓰기/읽기·출력 토큰)을 `build.json`에 남긴다 — 책 한 권을 넣는 비용을 실측으로 쌓는다.
