# 책담

책을 읽고, 담이와 이야기하고, 도서관에서 함께 읽는 사람을 만나는 독서 앱입니다.

[App Store](https://apps.apple.com/kr/app/id6802180389) · [Google Play](https://play.google.com/store/apps/details?id=com.chaekdam.mobile)

3인 팀으로 개발해 양대 스토어에서 운영하고 있습니다. 저는 팀장·풀스택 개발자로 원문 검색과 책 카드, 도서관 방·독서 상태 연동, 배포와 운영을 맡았습니다. 명세를 바탕으로 AI 코딩 도구를 활용하고, 생성된 코드를 검토·수정하며 개발했습니다.

이 저장소에는 서비스에서 가져온 핵심 코드와 개발 당시 명세를 담았습니다.

## 주요 구현

### 책 원문 검색

독자의 질문에 맞는 책 속 대목을 찾아 담이에게 전달합니다. 대목마다 예상 질문을 붙여 색인하고, 벡터 검색과 BM25 결과를 합칩니다. 답변에는 찾은 원문을 사용합니다.

[명세](specs/103-book-passages/spec.md) · [데이터 모델](specs/103-book-passages/data-model.md) · [검색 코드](excerpts/book_text/retriever.py) · [실험 기록 요약](docs/01-book-text.md)

### 책 카드

책 정보를 출처와 함께 정리해 대화에 사용합니다. 11월 18일 운영 결정에 따라 나무위키 문서를 먼저 확인하고, 문서가 없으면 웹 검색을 사용합니다. 근거가 없는 항목을 걸러내고 검색 횟수, 출력 토큰, 재시도 횟수를 제한했습니다. 활용 가능한 출처가 제한돼 카드의 정보가 기본적인 수준에 머문 점은 아쉬움으로 남았습니다.

[명세](specs/104-book-card/spec.md) · [생성 API 계약](specs/104-book-card/contracts/internal-book-card.md) · [검증·호출 코드](excerpts/book_card/builder_excerpt.py) · [프롬프트](excerpts/book_card/prompts_excerpt.py)

### 도서관

방에 참여한 사람의 독서 상태와 시간을 공유합니다. 화면을 끄고 책을 읽을 때 상태 게시가 멈추는 문제를 다뤘고, 90초 동안 신호가 없으면 독서 상태를 해제하던 정책을 변경했습니다.

[서버](excerpts/presence/PresenceService.java) · [모바일](excerpts/mobile/use-presence-publisher.ts) · [설계 배경](docs/03-presence-and-operations.md)

### 운영 중 DB 연결 장애

AWS 운영 당시 RDS 비밀번호가 자동 교체된 뒤 DB 연결이 실패했습니다. Secrets Manager JDBC 드라이버와 필요한 IAM 권한을 적용했습니다.

[설정과 장애 대응](excerpts/rotation/README.md)

## 명세와 코드

`specs/`에는 원본 명세·데이터 모델·API 계약을, `excerpts/`에는 원본 코드와 선택한 함수 발췌를 담았습니다. 명세는 팀에서 사용한 개발 문서로, 일부 초기 설계와 후속 변경이 함께 남아 있습니다. [명세 안내](specs/README.md)에서 파일 구성과 변경 사항을 확인할 수 있습니다.

전체 앱을 실행하려면 원본 모노레포가 필요합니다. 아래 검사는 발췌한 로직을 별도로 확인하는 예제입니다. 코드 출처와 발췌 범위는 [기존 코드](PROVENANCE.json), [AI 코드](PROVENANCE-AI.json), [명세](PROVENANCE-SPECS.json)에 기록했습니다.

## 예제 실행

저장소 루트에서 실행합니다. API 키나 외부 서비스 연결은 필요하지 않습니다.

```sh
# Python 3.11 이상: 검색 입력 구성·출처 검증
python checks/check_ai_excerpts.py
```

```powershell
# JDK 21, PowerShell: 독서 상태·시간 계산
./run-checks.ps1
```

책 원문, 사용자 데이터, 운영 인증값은 포함하지 않았습니다. 코드 열람용 저장소이며 별도의 오픈소스 라이선스는 부여하지 않았습니다.
