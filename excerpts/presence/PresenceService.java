package com.chaekdam.userservice.presence;

import com.chaekdam.userservice.book.BookRepository;
import com.chaekdam.userservice.common.ApiException;
import com.chaekdam.userservice.common.ErrorResponse;
import com.chaekdam.userservice.conversation.ConversationErrorCode;
import com.chaekdam.userservice.presence.UserPresenceRepository.RoomPresenceRow;
import com.chaekdam.userservice.presence.dto.PresenceDtos.*;
import com.chaekdam.userservice.room.RoomErrorCode;
import com.chaekdam.userservice.room.RoomMemberRepository;
import java.time.Duration;
import java.time.Instant;
import java.util.List;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * 참여 현황 (023 · 이슈 #47).
 *
 * <p><b>게시는 사용자 단위, 조회는 방 단위다</b>(research.md R2). 저장이 사용자당 한 행이라 한 번 게시하면 참여 중인 모든 방이 같은 값을 본다 —
 * FR-020("모든 방에 전파")이 저장 구조로 성립하며 앱은 자신이 몇 개의 방에 있는지 알 필요가 없다.
 *
 * <p><b>접는 자리를 이 클래스 한 곳에 모았다.</b> 조회 응답의 상태가 {@code IDLE}이 되는 경우는 <b>책 없음 하나</b>이며, 조건이 흩어지면 "읽는
 * 중인데 책이 없는" 응답이 조용히 새어 나간다.
 *
 * <p><b>시간 경과로는 접지 않는다.</b> 마지막으로 게시된 상태를 무기한 유지한다 — 2026-08-09에 끊김 판정(90초)을 폐기했다(#49 · C23① 번복).
 * 근거는 {@code specs/023-room-presence/research-app.md} R1이며 요지는 둘이다: iOS는 백그라운드에서 게시 시도 자체가 없어 "게시
 * 2회 누락"이라는 전제가 성립하지 않고, 009 FR-006이 화면 꺼짐을 정상 독서로 규정하므로 판정을 두면 <b>실제로 읽는 사람이 사라진다</b>.
 *
 * <p><b>잠금이 없다.</b> 한 사용자의 행을 그 사용자만 쓰고 조회는 읽기뿐이라 경합할 자리가 없다 — #46의 비관적 잠금은 정원 판정 때문이었고 여기엔 그런 판정이
 * 없다. 게시의 동시 요청은 {@code ON CONFLICT}가 흡수한다.
 */
@Service
@RequiredArgsConstructor
public class PresenceService {

  /** 클라이언트가 보내는 값이라 범위만 막는다. 24시간을 넘는 한 번의 독서는 없다 */
  static final int MAX_ELAPSED_SECONDS = 86_400;

  private final UserPresenceRepository userPresenceRepository;
  private final RoomMemberRepository roomMemberRepository;
  private final BookRepository bookRepository;

  // ── 게시 (US3) ───────────────────────────────────────────────────────────

  /**
   * 내 현황 게시 (contracts §2).
   *
   * <p><b>방 참여 여부를 보지 않는다.</b> 009 FR-020이 "방에 참여하지 않은 상태에서도 타이머의 모든 기능이 정상 동작해야 한다"고 요구하므로, 게시는
   * 언제나 성공하고 읽어 갈 방이 없을 뿐이다.
   */
  @Transactional
  public MyPresenceResponse publish(Long userId, PublishPresenceRequest request) {
    PublishPresenceRequest body =
        request == null ? new PublishPresenceRequest(null, null, null) : request;

    TimerState timerState = parseTimerState(body.timerState());

    Long bookId = null;
    int elapsedSeconds = 0;
    if (timerState != TimerState.IDLE) {
      bookId = requireOwnedBookId(userId, body.bookId());
      elapsedSeconds = requireValidElapsed(body.elapsedSeconds());
    }

    userPresenceRepository.upsert(userId, timerState.name(), bookId, elapsedSeconds);

    // 저장 직후의 값을 그대로 돌려준다 — 앱이 서버에 무엇이 기록됐는지 확인할 수 있다
    UserPresence saved = userPresenceRepository.findById(userId).orElseThrow();
    return new MyPresenceResponse(
        saved.getTimerState(),
        saved.getCurrentBookId() == null ? null : String.valueOf(saved.getCurrentBookId()),
        saved.getElapsedSeconds(),
        saved.getLastSeenAt());
  }

  // ── 조회 (US1·US4) ───────────────────────────────────────────────────────

  /**
   * 그 방의 참여 현황 (contracts §1).
   *
   * <p>참여자가 아니면 <b>없는 방과 같은 404</b>다(FR-017 — #46이 세운 기준). 403을 주면 "그 id의 방은 있다"가 새고, 공개 목록에 없는 비공개
   * 방의 존재까지 드러난다.
   */
  @Transactional(readOnly = true)
  public RoomPresenceResponse getRoomPresence(Long userId, String rawRoomId) {
    Long roomId = parseId(rawRoomId);
    if (roomId == null || roomMemberRepository.findByRoomIdAndUserId(roomId, userId).isEmpty()) {
      throw roomNotFound();
    }

    Instant now = Instant.now();
    List<RoomPresenceItem> items =
        userPresenceRepository.findRoomPresence(roomId).stream()
            .map(row -> toItem(row, userId, now))
            .toList();

    return new RoomPresenceResponse(items, now);
  }

  // ── 내부 ────────────────────────────────────────────────────────────────

  /**
   * 한 행을 응답 항목으로 — <b>접기가 여기서 일어난다</b>.
   *
   * <p>저장된 상태가 {@code RUNNING}·{@code PAUSED}여도 <b>책 없음</b>이면 {@code IDLE}로 내보낸다 — 읽던 책이 서재에서
   * 삭제됐거나(ON DELETE SET NULL) 애초에 없는 경우다. 무슨 책인지 드러나지 않는 읽는 상태는 022 FR-022③이 열거한 공개 항목의 밖이다.
   *
   * <p><b>시간 경과로는 접지 않는다</b>(FR-023 · #49). 마지막 게시가 얼마나 오래됐든 그 상태를 그대로 낸다.
   *
   * <p><b>{@code PAUSED}는 접지 않는다</b> — 헌장 v3.1.0이 그것을 공유 항목으로 인정한다(research.md R3).
   *
   * <p><b>{@code stored == null}이 첫 항인 것이 {@code lastSeenAt}의 null 안전을 겸한다.</b> 게시한 적 없는 참여자는 조인에서
   * {@code timerState}부터 아래가 전부 null이므로({@code RoomPresenceRow} 주석) 여기서 {@code IDLE}로 걸러져 {@code
   * elapsedOf}에 닿지 않는다 — 컬럼 자체는 {@code NOT NULL}이라 그 밖의 null 경로가 없다.
   */
  private RoomPresenceItem toItem(RoomPresenceRow row, Long viewerId, Instant now) {
    TimerState stored =
        row.getTimerState() == null ? null : TimerState.valueOf(row.getTimerState());

    boolean hasBook = row.getBookId() != null;

    TimerState timerState =
        (stored == null || stored == TimerState.IDLE || !hasBook) ? TimerState.IDLE : stored;

    boolean isMe = viewerId.equals(row.getUserId());
    if (timerState == TimerState.IDLE) {
      return new RoomPresenceItem(
          String.valueOf(row.getRoomMemberId()),
          row.getDisplayName(),
          isMe,
          timerState,
          null,
          null);
    }

    return new RoomPresenceItem(
        String.valueOf(row.getRoomMemberId()),
        row.getDisplayName(),
        isMe,
        timerState,
        new BookView(
            String.valueOf(row.getBookId()),
            row.getBookTitle(),
            row.getBookAuthor(),
            row.getBookPublisher(),
            row.getBookCoverImageUrl()),
        elapsedOf(row, timerState, now));
  }

  /**
   * 경과 시간 — <b>서버가 낸다</b>(research.md R4).
   *
   * <p>보는 쪽이 계산하면 그 기기의 시계가 틀어진 만큼 남의 독서 시간이 틀어진다. 앱이 잰 값에 <b>흐른 시간만</b> 더하며, {@code PAUSED}는 멈춰
   * 있으므로 더하지 않는다 — 흐르는 값처럼 보이면 낡은 값을 최신인 것처럼 보여주는 것이 된다(FR-017).
   */
  private int elapsedOf(RoomPresenceRow row, TimerState timerState, Instant now) {
    int stored = row.getElapsedSeconds() == null ? 0 : row.getElapsedSeconds();
    if (timerState != TimerState.RUNNING) {
      return stored;
    }
    long flowed = Duration.between(row.getLastSeenAt(), now).getSeconds();
    return (int) Math.min((long) stored + Math.max(flowed, 0L), MAX_ELAPSED_SECONDS);
  }

  private TimerState parseTimerState(String raw) {
    try {
      return TimerState.valueOf(raw);
    } catch (IllegalArgumentException | NullPointerException e) {
      throw new ApiException(
          HttpStatus.BAD_REQUEST, ErrorResponse.REQUEST_INVALID, "요청 형식이 올바르지 않아요.");
    }
  }

  /** 남의 책으로 게시해 방에 노출시키는 경로를 막는다. 없는 책과 같은 404다(004·015 기준) */
  private Long requireOwnedBookId(Long userId, String rawBookId) {
    if (rawBookId == null || rawBookId.isBlank()) {
      throw new ApiException(
          HttpStatus.UNPROCESSABLE_ENTITY,
          PresenceErrorCode.PRESENCE_BOOK_REQUIRED,
          "읽는 책이 있어야 상태를 알릴 수 있어요.");
    }
    Long bookId = parseId(rawBookId);
    if (bookId == null || !bookRepository.existsByIdAndUserId(bookId, userId)) {
      throw new ApiException(
          HttpStatus.NOT_FOUND, ConversationErrorCode.BOOK_NOT_FOUND, "서재에 없는 책이에요.");
    }
    return bookId;
  }

  private int requireValidElapsed(Integer raw) {
    if (raw == null || raw < 0 || raw > MAX_ELAPSED_SECONDS) {
      throw new ApiException(
          HttpStatus.UNPROCESSABLE_ENTITY,
          PresenceErrorCode.PRESENCE_ELAPSED_INVALID,
          "읽은 시간이 올바르지 않아요.");
    }
    return raw;
  }

  /** 숫자가 아니면 null — 호출부가 404로 옮긴다(형식 오류와 없는 대상을 구분해 알리지 않는다) */
  private Long parseId(String raw) {
    if (raw == null) {
      return null;
    }
    try {
      return Long.valueOf(raw);
    } catch (NumberFormatException e) {
      return null;
    }
  }

  private static ApiException roomNotFound() {
    return new ApiException(
        HttpStatus.NOT_FOUND, RoomErrorCode.ROOM_NOT_FOUND, "그런 방이 없어요. 참여 코드를 다시 확인해 주세요.");
  }
}
