# 내부 계약: 책 대목을 먼저 준비하고 reply에서 재사용한다

#518 · 2026-11-19. [101 계획](../../101-partner-speech/context-preparation-plan.md). 공개 API 불변. 모든 경로는 기존 X-Internal-Token을 요구하며 내용/책명/질의를 로그에 남기지 않는다. 데이터만 전달하고 프롬프트는 Python 소유다.

## POST /internal/ai/book-texts/prepare

요청 `{"book":{"title":"합성 책","author":"합성 저자"},"query":"현재 마지막 사용자 발화"}`. 사용자/책 DB id·개인 기억·persona·전체 이력 없음. Python 기존 lookup과 동일하며 LLM 호출 없음.

응답은 book/query를 그대로 결합해 돌려주고 status=off|none|unavailable|used, passages[], buildId(nullable), reason(nullable)를 갖는다. passages 원소는 order(int), text(str), position(str), chapter(nullable str)다. 현재 BookTextStore의 원문 순서를 그대로 보존한다. used는 유효한 buildId와 비어 있지 않은 passages를 요구한다. 다른 status는 passages=[]다. off는 기능OFF, none은 연결 원문 없음, unavailable은 판/모델/검색/timeout/불러오기 실패다. reason은 고정 집합(timeout/error/stale/mismatch/overloaded 등 구현에서 명시), 내용/예외 메시지를 넣지 않는다.

기존 top-k/검색 상한 그대로다. 새 준비 경로를 위해 대목 수나 텍스트를 임의로 잘라서는 안 된다. 정상 범위를 벗어난 응답/필드 조합은 Java가 unavailable로 처리한다. FastAPI 일반 잘못된 요청의422와 토큰 인증 계약은 기존과 같다.

## /reply의 optional preparedBookText

- absent/null: 기존 lookup 경로. Java OFF 또는 prepare404에서 키 자체를 생략한다.
- supplied: 위 응답 자료다. 현재 reply.book 및 마지막 USER.content와 exact match를 확인한다. used는 현재 store의 판·모델·해당 작품 제공 상태도 확인한다. 불일치/stale는 unavailable로 취급하고 재검색하지 않는다.
- BOOK_TEXT_ENABLED=false면 supplied를 사용하지 않는다.
- 정상 used는 기존 attach_book_passages 및 unsupported_quotes에 동일한 passages를 전달한다. none/off/unavailable은 본문 없이 기존 답변을 이어 간다.
- prepare timeout/5xx/형식 오류/큐 거절은 Java가 현재 book/query를 담은 unavailable로 전달한다. absent로 바꿔 같은 작업을 다시 수행하지 않는다. 이 상태는 공개 응답에 노출하지 않는다.

## 호환/판 변경

구 Java는 optional 필드를 모르므로 새 Python이 기존처럼 검색한다. 구 Python은 prepare404이므로 새 Java가 이전 reply wire를 보낸다. 그 밖에 준비 요청이 시작됐을 수 있는 실패는 재검색하지 않는다. 새 기능은 양 서비스가 배포된 뒤 별도 flag로 켠다.

준비 이후 색인이 교체/삭제되면 예전 대목을 모델에 보내지 않는다. 이 검사는 현재 판 메타데이터 조회이며 임베딩/검색을 반복하지 않는다. 요청 간 prepared 자료 저장이나 새 캐시는 없다. 개인 자료 공급 직전 검사는 102가 그대로 수행한다.

## 구현 세부 (#518 구현 시 확정 · 2026-11-19)

위 계약을 바꾸지 않고 구현이 정한 값이다.

- `reason` 고정 집합(`app/book_text/store.py` `REASONS`): `timeout` · `error` · `no_build` · `model_mismatch` · `not_in_build` · `empty`(빈 검색 결과·빈 질의) · `stale`(준비 뒤 판 교체·원문 삭제·모델 변경) · `mismatch`(book·query 불일치) · `invalid`(상태·필드 조합 위반, used인데 buildId 없음, 대목 수가 top-k 초과) · `overloaded`(Java 실행기 거절). 판 없음·모델 불일치 등에도 이제 원인 낱말이 붙지만 계측 결과(#504)를 바꾸는 것은 `timeout`뿐이다.
- prepare 응답의 nullable 키(`buildId`·`reason`·대목 `chapter`)는 null로 싣는다. 검증 실패 422의 code는 `REQUEST_INVALID`다(persona가 없는 요청 — 책 카드와 같다). 처리 중 예외는 200 unavailable/`error`다.
- Java는 prepare 응답을 보낸 book·query와 정확히 같고, 상태가 네 값 중 하나이며, used면 buildId(공백 아님)와 1~32개 대목(각 order·text·position 있음)이 있고 그 밖의 상태는 대목이 비었을 때만 받는다. 아니면 `invalid`다. 대목을 자르지 않는다.
- reply의 상태 값이 네 값 밖이면 FastAPI 422다(Java는 정규화한 값만 보낸다). 조합 위반·top-k 초과는 422가 아니라 unavailable/`invalid`다.
- reply가 준비 결과를 쓰면 `book_text` 계측 줄을 남기지 않는다(검색이 아니다). ai_call 로그 필드에 `book_text_via=prepared`가 더해진다. 키가 없는 기존 경로의 필드는 그대로다.
- 계측: Java `context_prepare`(준비 시작~reply 직전 회수, 요청 스레드, 그 사이 기억·카드 준비 포함)·`book_prepare_http`(실행기 스레드, 큐에서 만료돼 보내지 않으면 `skipped`). Python operation `book_prepare`(그 안에 기존 `book_text` 한 줄). 404는 `book_prepare_http=unavailable`·`context_prepare=skipped`다. HTTP 200의 결과는 used=ok · none=empty · off=skipped · unavailable(원인 timeout)=timeout · 그 밖의 unavailable=unavailable이고 context_prepare도 같은 표를 쓴다. 실행기 거절은 context_prepare를 시작 때가 아니라 회수 때(unavailable) 또는 회수 없는 닫기 때(error) 한 번 끝낸다. 전송 상한은 연결·읽기 각각이며 1ms~int 밀리초만 받는다(0·1ms 미만·넘침은 기동 실패).
- Java 설정: `chaekdam.context-preparation.parallel-enabled`(`CONTEXT_PREPARATION_PARALLEL_ENABLED`, 기본 false) · `book-text-deadline: PT0.6S` · `book-text-transport-timeout: PT0.6S`(연결·읽기 각각). 실행기 작업자4·큐16·즉시 거절·데몬 아님.
