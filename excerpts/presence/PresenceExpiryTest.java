package com.chaekdam.userservice.presence;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

/**
 * 게시가 끊겨도 마지막 상태가 유지된다 (023 FR-023 · SC-003).
 *
 * <p><b>이 파일은 2026-08-09에 반전됐다.</b> 원래는 "90초가 지나면 읽는 상태로 남지 않는다"를 단언했으나, #49에서 끊김 판정을 폐기하면서 정반대를
 * 확인하게 됐다(C23① 번복 · research-app.md R1). 90초의 근거였던 "게시 주기 30초의 2회 누락"이 <b>iOS 백그라운드에서 게시 시도 자체가
 * 없어</b> 성립하지 않고, 009 FR-006이 화면 꺼짐을 정상 독서로 규정하므로 판정을 두면 실제로 읽는 사람이 사라진다.
 *
 * <p>여기서 확인하는 것은 <b>"시간이 지나도 아무 일이 일어나지 않는다"</b>이다. 없어진 동작을 지키는 테스트라 어색해 보이지만, 이것이 없으면 다음 사람이 "유령
 * 참여자가 남는다"를 결함으로 보고 판정을 되살린다 — 그 되살림을 여기서 막는다.
 *
 * <p>{@code last_seen_at}을 과거로 밀어 넣는 방식은 그대로다. 서비스에 테스트용 시계를 주입하지 않는 것이 의도다 — 그러면 운영에서 쓰지 않는 분기가
 * 코드에 남는다.
 */
class PresenceExpiryTest extends PresenceApiTestBase {

  @Test
  @DisplayName("오래 게시가 없어도 읽는 상태 그대로다 (FR-023)")
  void staleMemberStaysReading() throws Exception {
    String roomId = seedRoom(tokenA, "방");
    joinRoom(tokenB, roomId, "민이네 담이");
    publish(tokenA, publishBody("RUNNING", bookIdA, 600)).andExpect(status().isOk());

    ageLastSeen(userIdA, 91);

    roomPresence(tokenB, roomId)
        .andExpect(jsonPath("$.items[0].timerState").value("RUNNING"))
        .andExpect(jsonPath("$.items[0].book").exists());
  }

  @Test
  @DisplayName("아무리 오래돼도 접히지 않는다 — 시한이 없다")
  void veryOldPresenceIsStillNotFolded() throws Exception {
    String roomId = seedRoom(tokenA, "방");
    publish(tokenA, publishBody("RUNNING", bookIdA, 600)).andExpect(status().isOk());

    // 하루를 밀어도 마찬가지다. 90초·15분 같은 경계가 아예 없다는 것이 요지다
    ageLastSeen(userIdA, 86_400);

    roomPresence(tokenA, roomId).andExpect(jsonPath("$.items[0].timerState").value("RUNNING"));
  }

  @Test
  @DisplayName("일시정지도 유지된다 — 멈춘 경과 시간까지 그대로다")
  void stalePausedStaysPaused() throws Exception {
    String roomId = seedRoom(tokenA, "방");
    publish(tokenA, publishBody("PAUSED", bookIdA, 300)).andExpect(status().isOk());

    ageLastSeen(userIdA, 91);

    roomPresence(tokenA, roomId)
        .andExpect(jsonPath("$.items[0].timerState").value("PAUSED"))
        .andExpect(jsonPath("$.items[0].book").exists())
        // PAUSED는 멈춰 있으므로 흐른 시간을 더하지 않는다 (FR-017)
        .andExpect(jsonPath("$.items[0].elapsedSeconds").value(300));
  }

  @Test
  @DisplayName("RUNNING의 경과는 계속 이어 세어진다 — 이것이 폐기의 대가다")
  void runningElapsedKeepsGrowingWhilePublishingIsGone() throws Exception {
    String roomId = seedRoom(tokenA, "방");
    publish(tokenA, publishBody("RUNNING", bookIdA, 600)).andExpect(status().isOk());

    ageLastSeen(userIdA, 200);

    // 600 + 흐른 200초. 게시가 끊겨도 서버가 이어 세므로 값이 커진다 — 수용한 대가다
    roomPresence(tokenA, roomId)
        .andExpect(
            jsonPath("$.items[0].elapsedSeconds")
                .value(
                    org.hamcrest.Matchers.both(org.hamcrest.Matchers.greaterThanOrEqualTo(795))
                        .and(org.hamcrest.Matchers.lessThanOrEqualTo(810))));
  }

  @Test
  @DisplayName("응답과 저장된 값이 어긋나지 않는다 — 접는 경로가 없다")
  void responseMatchesTheStoredRow() throws Exception {
    String roomId = seedRoom(tokenA, "방");
    publish(tokenA, publishBody("RUNNING", bookIdA, 600)).andExpect(status().isOk());
    ageLastSeen(userIdA, 200);

    roomPresence(tokenA, roomId).andExpect(jsonPath("$.items[0].timerState").value("RUNNING"));

    // 폐기 전에는 여기서 둘이 갈렸다 — DB는 RUNNING, 응답은 IDLE
    assertThat(userPresenceRepository.findById(userIdA).orElseThrow().getTimerState())
        .isEqualTo(TimerState.RUNNING);
  }

  @Test
  @DisplayName("앱이 IDLE을 게시하면 그때 정리된다 — 정리는 사용자가 한다")
  void publishingIdleIsWhatClearsIt() throws Exception {
    String roomId = seedRoom(tokenA, "방");
    publish(tokenA, publishBody("RUNNING", bookIdA, 600)).andExpect(status().isOk());
    ageLastSeen(userIdA, 86_400);

    // 하루가 지나도 서버는 안 접는다
    roomPresence(tokenA, roomId).andExpect(jsonPath("$.items[0].timerState").value("RUNNING"));

    // 앱이 다시 열리며 IDLE을 게시하는 것이 유일한 정리 경로다 (architecture §8.1 게시 시점 ③)
    publish(tokenA, publishBody("IDLE", null, null)).andExpect(status().isOk());

    roomPresence(tokenA, roomId)
        .andExpect(jsonPath("$.items[0].timerState").value("IDLE"))
        .andExpect(jsonPath("$.items[0].book").value(org.hamcrest.Matchers.nullValue()))
        .andExpect(jsonPath("$.items[0].elapsedSeconds").value(org.hamcrest.Matchers.nullValue()));
  }
}
