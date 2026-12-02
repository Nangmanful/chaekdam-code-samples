import { useQueryClient } from '@tanstack/react-query';
import { useCallback, useEffect, useRef } from 'react';
import { AppState } from 'react-native';

import {
  publishMyPresence,
  type PresenceTimerState,
  type PublishPresenceRequest,
} from './presence-api';
import { getTokens } from '@/features/auth/token-storage';
import { useReadingRoomFlowStore } from '@/features/reading-room/store/reading-room-flow-store';
import { devLogWarn } from '@/lib/dev-log';
import { queryKeys } from '@/lib/query-keys';

/**
 * 내 참여 현황 게시 (023 FR-020·021 · 009 FR-019).
 *
 * ## 왜 루트 레이아웃에 하나만 두는가
 *
 * **FR-021** — *"내 상태의 전파는 방 화면을 보고 있지 않은 동안에도(로비·다른 탭·화면 꺼짐·
 * 보조 행동 화면) 유지되어야 한다."* 로비나 타이머 화면에 두면 그 화면을 벗어나는 순간
 * 게시가 끊긴다. 026(독서 중 대화)·024(문장 추출)로 이동해도 상태는 `RUNNING`이어야 하므로
 * (C23③) 게시가 그 화면들에서도 살아 있어야 한다.
 *
 * ## 부르는 때 넷 (아키텍처 §8.1)
 *
 * 1. **타이머 상태 전이** — 시작·일시정지·재개·종료
 * 2. **30초 heartbeat** — 타이머가 도는 동안. 끊김 판정이 폐기된 뒤에도 남는 이유는
 *    **경과 시간을 최신으로 유지하고 앞선 게시 실패를 회복**하기 위함이다
 * 3. **앱을 열 때 1회** — 강제 종료로 남은 낡은 상태를 정리한다. 앱이 새로 시작하면 타이머가
 *    `IDLE`이므로 그 게시가 곧 정리다. **끊김 판정을 없앤 대가를 여기서 갚는다**
 *    (research-app.md R1·R4)
 * 4. **백그라운드로 갈 때 1회** — 마지막 값을 남긴다. 이후 서버가 `RUNNING`을 이어 센다
 *
 * ## 게시 실패는 타이머를 막지 않는다
 *
 * 009 FR-020이 *"참여 현황 전파의 실패나 대상 없음이 측정·일시정지·완료를 막아서는 안
 * 된다"*고 한다. 실패는 로그만 남기고 **다음 heartbeat가 회복한다**(contracts/api.md §4).
 */

/** 아키텍처 §8.1 확정. 조회 주기와 같은 값이지만 서로 다른 이유로 정해졌다 */
export const PRESENCE_HEARTBEAT_MS = 30_000;

type Phase = ReturnType<typeof useReadingRoomFlowStore.getState>['phase'];

/**
 * 흐름 단계 → 게시할 타이머 상태.
 *
 * `CONFIRMED`·`SAVED`는 **읽기가 끝난 뒤의 정리 단계**라 방에서는 `IDLE`이다 — 사용자는
 * 이미 책을 덮었고 기록을 정리하는 중이다.
 */
function toTimerState(phase: Phase): PresenceTimerState {
  if (phase === 'RUNNING') return 'RUNNING';
  if (phase === 'PAUSED') return 'PAUSED';
  return 'IDLE';
}

/**
 * 지금 보낼 본문 — 스토어에서 그 자리에서 읽는다.
 *
 * 컴포넌트 밖에 두는 것이 의도다. 렌더 주기와 무관하게 **부르는 순간의 값**이어야 하고,
 * 그래야 heartbeat·`AppState` 콜백이 낡은 클로저를 붙들지 않는다.
 */
function buildBody(): PublishPresenceRequest {
  const state = useReadingRoomFlowStore.getState();
  const timerState = toTimerState(state.phase);
  if (timerState === 'IDLE') return { timerState };

  return {
    timerState,
    bookId: state.selectedBook?.id,
    // 측정의 정본은 009의 스토어다 — 여기서 다시 세지 않는다(측정 로직 두 벌 금지)
    elapsedSeconds: Math.floor(state.getElapsedMs() / 1000),
  };
}

export function usePresencePublisher() {
  const queryClient = useQueryClient();

  /**
   * 마지막으로 **성공한** 게시의 본문. 같은 상태를 거듭 보내지 않기 위한 것이다.
   *
   * 실패했으면 `null`로 두어(dirty) 다음 기회에 다시 보낸다 — 그래서 `IDLE`로 정착한
   * 뒤에도 게시가 실패한 상태면 heartbeat가 멈추지 않는다.
   */
  const lastPublished = useRef<string | null>(null);

  const publish = useCallback(async () => {
    const body = buildBody();
    const signature = JSON.stringify(body);
    if (lastPublished.current === signature) return;

    /**
     * **세션이 없으면 게시하지 않는다.**
     *
     * 이 훅은 루트 레이아웃에 있고 그 스택은 `index`(로딩)·`login`·`onboarding`을 포함해
     * **로그인 이전부터 마운트돼 있다.** 조건이 없으면 로그인하지 않은 사용자가 401을
     * 30초마다 영구히 반복한다(research-app.md R4).
     */
    const tokens = await getTokens().catch(() => null);
    if (tokens?.accessToken == null) return;

    try {
      await publishMyPresence(body);
      lastPublished.current = signature;
      /**
       * **방금 올린 것을 바로 되받는다.** 그러지 않으면 내 아바타가 다음 폴링(최대 30초)
       * 까지 옛 모습으로 남는다 — 타이머는 "읽는 중"인데 내 담이는 자고 있는 상태가 된다
       * (2026-08-09 실기기).
       *
       * 낙관적으로 화면만 고치지 않는 이유는 **값의 출처를 하나로 두기 위해서**다.
       * 경과 시간처럼 서버가 계산하는 값이 섞여 있어, 앱이 흉내 내면 내 화면과 남의
       * 화면이 다른 규칙으로 그려진다. 왕복 한 번이면 그럴 일이 없다.
       *
       * 같은 상태를 거듭 보내지 않으므로(위 `signature` 비교) **실제로 바뀔 때만** 돈다 —
       * heartbeat만으로는 무효화가 일어나지 않는다.
       */
      void queryClient.invalidateQueries({ queryKey: queryKeys.rooms.presenceAll() });
    } catch {
      // 실패해도 타이머는 그대로 간다(009 FR-020). dirty로 남겨 다음 기회에 회복한다
      lastPublished.current = null;
      devLogWarn('presence', '현황 게시 실패 — 다음 heartbeat가 회복한다');
    }
  }, [queryClient]);

  /** ① 상태 전이 + ③ 마운트 1회 — 스토어 구독이 둘을 함께 받는다 */
  useEffect(() => {
    void publish();

    return useReadingRoomFlowStore.subscribe((state, prev) => {
      if (state.phase === prev.phase) return;
      void publish();
    });
  }, [publish]);

  /**
   * ② 30초 heartbeat.
   *
   * 타이머가 돌지 않고 마지막 게시도 성공했으면 **아무것도 보내지 않는다** — 읽지 않는
   * 사용자가 30초마다 요청할 이유가 없다. 실패로 dirty인 동안에는 계속 시도한다.
   */
  useEffect(() => {
    const id = setInterval(() => {
      const phase = useReadingRoomFlowStore.getState().phase;
      const isTiming = phase === 'RUNNING' || phase === 'PAUSED';
      if (!isTiming && lastPublished.current !== null) return;
      void publish();
    }, PRESENCE_HEARTBEAT_MS);

    return () => clearInterval(id);
  }, [publish]);

  /**
   * ④ 백그라운드 전환 시 1회.
   *
   * iOS는 백그라운드에서 JS 타이머가 곧 멈춰 heartbeat이 서지 않는다. 나가기 직전의 값을
   * 남겨 두면 서버가 그 시각부터 이어 세므로 경과 시간이 어긋나지 않는다. 돌아올 때는
   * `'active'` 전이가 다시 게시한다.
   */
  useEffect(() => {
    const subscription = AppState.addEventListener('change', (next) => {
      if (next === 'background' || next === 'active') void publish();
    });

    return () => subscription.remove();
  }, [publish]);
}
