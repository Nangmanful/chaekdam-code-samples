# 책담 — 핵심 코드와 설계 판단

AI 독서 파트너와 대화하고 도서관에서 함께 읽는 사람의 상태를 확인하는 모바일 서비스입니다. 채용 검토를 위해 비공개 서비스의 핵심 코드를 발췌했습니다.

3인 팀의 팀장·풀스택 개발자로 책 원문 검색 실험·구현, 책 카드 생성·연동, 도서관 방·참여 상태 서버와 모바일 연결, 배포·운영 대응에 참여했습니다. AI 코딩 도구를 활용해 명세를 구현하고 코드를 검토·수정·통합했습니다. 사용자 기억 등 팀원이 주도한 기능은 개인 구현 사례에 포함하지 않았습니다.

[App Store](https://apps.apple.com/kr/app/id6802180389) · [Google Play](https://play.google.com/store/apps/details?id=com.chaekdam.mobile)

## 먼저 볼 자료

| 순서 | 사례 | 설명과 명세 | 코드에서 볼 판단 |
|---|---|---|---|
| 1 | 책 원문 RAG | [검색 설계·평가](docs/01-book-text.md) | 예상 질문 색인, 벡터+BM25 순위 결합, 원문 반환 |
| 2 | 책 카드 | [정보 확보·검증·비용](docs/02-book-card.md) | 출처 연결, 근거 없는 항목 제거, 검색·토큰·재시도 제한 |
| 3 | 도서관 | [상태 설계](docs/03-presence-and-operations.md) | 앱 연결 신호와 실제 독서 상태 분리 |
| 4 | 운영 대응 | [RDS 연결 장애](excerpts/rotation/README.md) | 비밀번호 자동 교체 대응과 IAM 권한 보완 |

## 구조

```text
docs/                         요구사항·판단·한계와 코드 연결
excerpts/book_text/            원문 검색·임베딩 원본 파일
excerpts/book_card/            카드 구조 원본 + 검증·프롬프트 발췌
excerpts/presence/             서버 상태 정책·DTO·원본 테스트
excerpts/mobile/               모바일 상태 게시·원본 테스트
excerpts/rotation/             운영 장애 대응 최소 설정 예시
demo/                         공개 검토용 Java 실행 예제
checks/                       합성 데이터로 발췌 함수 검사
PROVENANCE.json                기존 코드의 출처·커밋·해시
PROVENANCE-AI.json             추가한 AI 코드의 출처·행 범위·해시
```

## 확인 방법

Python 3.11 이상, 외부 패키지·네트워크·API 키 없이:

```sh
python checks/check_ai_excerpts.py
```

JDK 21, PowerShell:

```powershell
./run-checks.ps1
```

Python 검사는 원본에서 발췌한 순수 함수에 합성 데이터를 넣는다. Java 예제는 당시 상태 정책을 분리한 검토용 코드다. 전체 서비스 빌드, 원본 JUnit/Jest, 임베딩·LLM·DB·AWS 통합 검증은 포함하지 않는다. 각 사례의 구현 의도와 테스트 범위는 docs에 명시했다.

## 코드와 설명의 기준

기존 도서관 코드는 2026-08-10 역사적 스냅샷이다. AI 코드는 2026-12-03 읽은 로컬 작업 사본에서 발췌했으며 원격 최신 상태를 주장하지 않는다. 새로 작성한 공개 설명·검사 코드와 원본 발췌를 구분했다. 카드 품질의 한계와 PDF 업로드 구상은 사용자 설명을 반영했다.

원본 저장소 전체 이력, 인증값, 사용자 데이터, 책 원문·웹 수집 데이터, 생성 카드, 모델·색인 파일은 제외했다. 원본 코드의 내부 spec 번호는 출처 표시로 남아 있으며 필요한 내용은 공개 문서에 요약했다. 별도의 오픈소스 라이선스를 부여하지 않은 채용 검토용 자료다.
