package com.chaekdam.userservice.presence.dto;

import com.chaekdam.userservice.presence.TimerState;
import java.time.Instant;
import java.util.List;

/**
 * 참여 현황 API의 요청·응답 (023 contracts/api.md).
 *
 * <p><b>응답의 필드 목록이 곧 공유 범위다</b>(헌장 VII). {@link RoomPresenceItem}의 여섯 필드가 헌장이 열거한 항목과 일대일로 대응하며, 그
 * 밖의 것은 화면에 쓰지 않더라도 <b>싣지 않는다</b>(023 FR-026 MUST NOT). 편의로 필드를 하나 얹는 순간 공유 범위가 넓어지므로 테스트가 JSON 키
 * 집합을 정확히 비교한다.
 *
 * <p><b>{@code userId}가 없다.</b> 같은 id가 두 방에 보이면 "그 사람이 참여 중인 다른 방의 참여 사실"이 새고, 그것은 022 FR-023의 비공개
 * 목록이다(research.md R6). 대신 방 참여 단위인 {@code roomMemberId}를 쓰며, 이 값은 #46이 신고 대상 특정자로 남겨 둔 것이다.
 */
public final class PresenceDtos {

  private PresenceDtos() {}

  // ── 요청 ────────────────────────────────────────────────────────────────

  /**
   * 내 현황 게시.
   *
   * <p><b>{@code timerState}는 세 값을 그대로 받는다</b> — 009 FR-019가 알리기로 한 값을 서버가 버리지 않는다. 접는 것이 있다면 조회
   * 응답뿐이다(research.md R3).
   */
  public record PublishPresenceRequest(String timerState, String bookId, Integer elapsedSeconds) {}

  // ── 응답 ────────────────────────────────────────────────────────────────

  /** 게시 결과 — <b>자기 자신에 대한 것</b>이라 세 값이 그대로 실린다. 헌장 VII이 규정하는 것은 <i>같은 방의 다른 참여자에게</i> 공유되는 항목이다. */
  public record MyPresenceResponse(
      TimerState timerState, String bookId, int elapsedSeconds, Instant lastSeenAt) {}

  /**
   * 방 참여 현황의 한 항목.
   *
   * <p>{@code timerState}가 {@code IDLE}이면 {@code book}과 {@code elapsedSeconds}는 <b>언제나 null</b>이다 —
   * 읽고 있지 않은 사람의 책이 드러나면 022 FR-022③("타이머 동작 <b>중인</b> 책")의 밖이다.
   */
  public record RoomPresenceItem(
      String roomMemberId,
      String displayName,
      boolean isMe,
      TimerState timerState,
      BookView book,
      Integer elapsedSeconds) {}

  /**
   * 읽는 책 — 022 FR-022③의 <b>다섯 필드로 고정</b>.
   *
   * <p>{@code books} 엔티티를 그대로 직렬화하지 않는다. 같은 테이블에 {@code readingStatus}·별점·한 줄 리뷰가 있고 전부 022 FR-023의
   * 비공개 목록이라, 엔티티를 실으면 그 자리에서 위반이다(research.md R10).
   */
  public record BookView(
      String id, String title, String author, String publisher, String coverImageUrl) {}

  /**
   * 방 참여 현황 한 벌.
   *
   * <p><b>커서가 없다.</b> 정원이 8이라 페이지가 나뉘지 않는다 — 커서를 두면 없는 확장을 위해 계약이 커진다.
   *
   * <p>{@code serverTime}은 상세가 경과를 실시간으로 이어 셀 때의 기준점이다(spec Open Decisions 4의 재료 — 표시 방식은 #49가
   * 정한다).
   */
  public record RoomPresenceResponse(List<RoomPresenceItem> items, Instant serverTime) {}
}
