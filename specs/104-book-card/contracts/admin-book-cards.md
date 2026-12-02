# 계약: 운영자 책 카드 관리 (`/api/v1/admin/book-cards`)

user-service의 관리자 API다. 경로 전체를 `AdminAccessInterceptor`가 지킨다(#318 · 031과 같다). 식별자는 경로에 둔다 — 접근 로그가 경로만
남기므로(031 FR-002와 같은 이유). 공통 규칙(에러 envelope·casing)은 컨벤션 §2.

카드는 사용자 데이터가 아니다 — 이 API는 누가 그 책을 가졌는지·누가 대화했는지를 돌려주지 않는다.

## `GET /api/v1/admin/book-cards`

쿼리: `status`(선택, 상태 하나) · `q`(선택, 제목·저자 부분 일치 — 신고를 받은 운영자가 책 이름으로 찾는다).
최근 갱신순 200개까지.

```json
{
  "items": [
    { "id": 12, "title": "불편한 편의점", "author": "김호연 저", "status": "READY", "revision": 1,
      "builtAt": "2026-11-13T…Z", "generating": false, "attempts": 1, "updatedAt": "…" }
  ]
}
```

## `GET /api/v1/admin/book-cards/{id}`

`{summary, card, lastError}` — `summary`는 목록 행, `card`는 카드 문서 전체(항목과 `sourceRefs`, 출처 목록 `sources`, `build`).
`status`가 모르는 값이면 400 `REQUEST_INVALID`. 없으면 404 `ADMIN_BOOK_CARD_NOT_FOUND`.

## `POST /api/v1/admin/book-cards/{id}/regenerations` → 202

지금 카드를 그대로 쓰는 채로 새로 만든다(FR-022). 만드는 중이면 409 `ADMIN_BOOK_CARD_GENERATING`. 시도 횟수를 0으로 돌린다.
결과는 상세를 다시 읽어 본다(`generating`이 false가 되면 끝).

## `DELETE /api/v1/admin/book-cards/{id}` → 204

카드를 지우고 `REMOVED`로 둔다. 그 뒤 대화는 카드 없이 오가고 자동으로 다시 만들지 않는다(FR-022 · US6-2). 만드는 중에 빼면 그 작업의 결과는
버린다(`REMOVED`가 이긴다).

## 로그

컨트롤러가 다시 만들기·빼기마다 `admin_book_card action=<regenerate|remove> id=<id> admin=<adminUserId>` 한 줄. 제목은 남기지 않는다.
