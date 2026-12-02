package com.chaekdam.userservice.presence;

/**
 * 타이머 상태 (컨벤션 §1 {@code presence.timerState} · 아키텍처 §5).
 *
 * <p><b>세 값을 저장하고 게시받는다.</b> 009 FR-019가 타이머는 "진행 중 / 일시정지 / 종료"를 알린다고 정했다.
 *
 * <p>그중 <b>무엇이 남에게 나가는가는 조회 응답이 정한다</b>(헌장 VII · 023 FR-026 — 화면에 표시하지 않는 값이라도 전달되어서는 안 된다). 이
 * enum은 저장·게시 층의 것이라 개정 여부와 무관하다(research.md R3).
 *
 * <p>{@code readingStatus}(읽을 예정/읽는 중/읽음)와 <b>다른 개념</b>이다 — 섞어 쓰지 않는다(컨벤션 §1).
 */
public enum TimerState {
  /** 읽고 있지 않다. 게시된 적 없는 사용자도 조회에서는 이 값으로 보인다 */
  IDLE,
  /** 읽는 중. 조회 시 경과에 흐른 시간이 더해지는 유일한 상태다 */
  RUNNING,
  /** 잠깐 멈춤. 경과는 멈춘 값 그대로다 */
  PAUSED
}
