# 개발 명세

책담 저장소에서 실제 개발에 사용한 문서를 그대로 가져왔습니다. 2026-12-03 로컬 작업 사본 기준이며 파일 내용은 수정하지 않았습니다.

| 기능 | 요구사항 | 데이터 모델 | API·배치 계약 |
|---|---|---|---|
| 책 원문 근거 | [spec.md](103-book-passages/spec.md) | [data-model.md](103-book-passages/data-model.md) | [contracts](103-book-passages/contracts) |
| 책 카드 | [spec.md](104-book-card/spec.md) | [data-model.md](104-book-card/data-model.md) | [contracts](104-book-card/contracts) |

`spec.md`에는 사용자 시나리오, 수용 조건, 기능 요구사항과 목표 지표가 있습니다. `data-model.md`는 저장 구조를, `contracts/`는 요청·응답과 실패 처리를 정의합니다. 팀의 명세 전체 범위 중 이 저장소의 코드는 일부 구현을 보여줍니다.

## 읽을 때 참고할 점

- `Draft` 표시는 원본 그대로입니다. Success Criteria의 수치는 개발 목표이며 달성 결과가 아닙니다.
- 책 카드 초기 명세에는 원문이 있는 책을 제외한다고 적혀 있습니다. 이후 생성 API 계약에는 C45(2026-11-16)에 따라 원문이 있는 책도 카드를 만든다는 변경이 기록돼 있습니다.
- 이용 조건에 관한 미결 사항과 당시 결정 번호도 보존했습니다. 명세 자체를 현재 운영 상태나 법적 검토 완료의 증거로 사용하지 않습니다.
- 원본 문서에서 참조하는 비공개 이슈, 실험 기록(`docs/experiments`), 다른 기능의 명세(`101-partner-speech`)는 이 저장소에 포함하지 않았습니다. 해당 링크는 원본 문맥을 보존하기 위해 그대로 두었습니다.

원본 파일별 SHA-256은 [PROVENANCE-SPECS.json](../PROVENANCE-SPECS.json)에 있습니다. 별도로 정리한 [RAG 설명](../docs/01-book-text.md)과 [책 카드 설명](../docs/02-book-card.md)은 공개용 요약입니다.
