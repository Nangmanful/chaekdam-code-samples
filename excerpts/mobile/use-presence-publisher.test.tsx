import { act, render } from '@testing-library/react-native';
import { AppState } from 'react-native';

import { useReadingRoomFlowStore } from '@/features/reading-room/store/reading-room-flow-store';
import { usePresencePublisher } from '../use-presence-publisher';

/**
 * 참여 현황 게시 (023 FR-020·021 · 009 FR-019 · #49).
 *
 * **여기서 고정하는 것은 "언제 부르는가"와 "언제 안 부르는가"다.** 뒤가 더 중요하다 —
 * 로그인 전에 부르면 401이 30초마다 영구히 반복되고, `IDLE`로 정착한 뒤에도 계속 부르면
 * 읽지 않는 사용자가 요청을 쏟는다.
 */

const mockPublish = jest.fn();
jest.mock('../presence-api', () => ({
  ...jest.requireActual('../presence-api'),
  publishMyPresence: (...args: unknown[]) => mockPublish(...args),
}));

let mockTokens: { accessToken: string; refreshToken: string } | null = {
  accessToken: 'at',
  refreshToken: 'rt',
};
jest.mock('@/features/auth/token-storage', () => ({
  getTokens: () => Promise.resolve(mockTokens),
}));

const mockInvalidate = jest.fn();
jest.mock('@tanstack/react-query', () => ({
  ...jest.requireActual('@tanstack/react-query'),
  useQueryClient: () => ({ invalidateQueries: mockInvalidate }),
}));

function Harness() {
  usePresencePublisher();
  return null;
}

/** 마이크로태스크(게시의 `await`)를 흘려보낸다 */
async function flush() {
  await act(async () => {
    await Promise.resolve();
    await Promise.resolve();
  });
}

async function advance(ms: number) {
  await act(async () => {
    jest.advanceTimersByTime(ms);
    await Promise.resolve();
  });
}

const BOOK = {
  id: '77',
  title: '책',
  author: '지은이',
  coverImageUrl: 'https://example.test/c.jpg',
  coverImageFallbackUrl: null,
};

beforeEach(() => {
  jest.useFakeTimers();
  mockInvalidate.mockReset();
  mockPublish.mockReset().mockResolvedValue({});
  mockTokens = { accessToken: 'at', refreshToken: 'rt' };
  useReadingRoomFlowStore.getState().resetFlow();
});

afterEach(() => {
  jest.useRealTimers();
});

describe('마운트 (게시 시점 ③)', () => {
  /**
   * 앱을 열 때의 `IDLE` 게시가 **끊김 판정 폐기의 대가를 갚는다** — 강제 종료로 서버에
   * 남은 낡은 `RUNNING`을 이것이 덮는다(research-app.md R1·R4).
   */
  it('앱을 열면 지금 상태를 1회 게시한다', async () => {
    render(<Harness />);
    await flush();

    expect(mockPublish).toHaveBeenCalledTimes(1);
    expect(mockPublish).toHaveBeenCalledWith({ timerState: 'IDLE' });
  });

  it('세션이 없으면 게시하지 않는다 — 401 반복을 막는다', async () => {
    mockTokens = null;

    render(<Harness />);
    await flush();
    await advance(30_000);
    await flush();

    expect(mockPublish).not.toHaveBeenCalled();
  });
});

describe('상태 전이 (게시 시점 ①)', () => {
  it('시작·일시정지·재개·종료가 각각 게시된다', async () => {
    render(<Harness />);
    await flush();
    mockPublish.mockClear();

    await act(async () => {
      useReadingRoomFlowStore.getState().startFlow(BOOK);
    });
    await flush();
    expect(mockPublish).toHaveBeenLastCalledWith(
      expect.objectContaining({ timerState: 'RUNNING', bookId: '77' }),
    );

    await act(async () => useReadingRoomFlowStore.getState().pauseTimer());
    await flush();
    expect(mockPublish).toHaveBeenLastCalledWith(
      expect.objectContaining({ timerState: 'PAUSED', bookId: '77' }),
    );

    await act(async () => useReadingRoomFlowStore.getState().resumeTimer());
    await flush();
    expect(mockPublish).toHaveBeenLastCalledWith(
      expect.objectContaining({ timerState: 'RUNNING' }),
    );

    await act(async () => useReadingRoomFlowStore.getState().confirmComplete());
    await flush();
    // CONFIRMED는 읽기가 끝난 뒤의 정리 단계라 방에서는 IDLE이다
    expect(mockPublish).toHaveBeenLastCalledWith({ timerState: 'IDLE' });
  });

  it('경과 시간을 함께 싣는다 — 스토어의 측정값 그대로다', async () => {
    render(<Harness />);
    await flush();
    mockPublish.mockClear();

    await act(async () => {
      useReadingRoomFlowStore.getState().startFlow(BOOK);
    });
    await flush();

    const body = mockPublish.mock.calls.at(-1)?.[0];
    expect(body.elapsedSeconds).toBe(
      Math.floor(useReadingRoomFlowStore.getState().getElapsedMs() / 1000),
    );
  });
});

/**
 * **게시가 성공하면 참여 현황을 바로 되받는다.**
 *
 * 그러지 않으면 내 아바타가 다음 폴링(최대 30초)까지 옛 모습으로 남는다 — 타이머는
 * "읽는 중"인데 내 담이는 자고 있는 상태가 된다(2026-08-09 실기기).
 */
describe('게시 직후 되받기', () => {
  it('상태가 바뀌어 게시되면 모든 방의 참여 현황을 무효화한다', async () => {
    render(<Harness />);
    await flush();
    mockInvalidate.mockClear();

    await act(async () => {
      useReadingRoomFlowStore.getState().startFlow(BOOK);
    });
    await flush();

    expect(mockInvalidate).toHaveBeenCalledWith({ queryKey: ['rooms', 'presence'] });
  });

  it('게시가 실패하면 무효화하지 않는다 — 되받을 것이 없다', async () => {
    mockPublish.mockRejectedValue(new Error('네트워크'));

    render(<Harness />);
    await flush();

    expect(mockInvalidate).not.toHaveBeenCalled();
  });

  it('보낼 것이 없으면 무효화도 없다 — heartbeat만으로 돌지 않는다', async () => {
    render(<Harness />);
    await flush();
    mockInvalidate.mockClear();

    await advance(30_000);
    await advance(30_000);
    await flush();

    expect(mockInvalidate).not.toHaveBeenCalled();
  });
});

describe('heartbeat (게시 시점 ②)', () => {
  it('타이머가 도는 동안 30초마다 보낸다', async () => {
    render(<Harness />);
    await flush();

    await act(async () => {
      useReadingRoomFlowStore.getState().startFlow(BOOK);
    });
    await flush();
    mockPublish.mockClear();

    await advance(30_000);
    await flush();

    expect(mockPublish).toHaveBeenCalled();
  });

  /** 읽지 않는 사용자가 30초마다 요청할 이유가 없다 */
  it('IDLE로 정착하고 게시가 성공했으면 더 보내지 않는다', async () => {
    render(<Harness />);
    await flush();
    mockPublish.mockClear();

    await advance(30_000);
    await advance(30_000);
    await flush();

    expect(mockPublish).not.toHaveBeenCalled();
  });

  it('같은 상태를 거듭 보내지 않는다', async () => {
    render(<Harness />);
    await flush();

    await act(async () => {
      useReadingRoomFlowStore.getState().startFlow(BOOK);
      useReadingRoomFlowStore.getState().pauseTimer();
    });
    await flush();
    const afterTransition = mockPublish.mock.calls.length;

    // PAUSED는 경과가 멈춰 있어 본문이 그대로다 — 두 번 보낼 이유가 없다
    await advance(30_000);
    await flush();

    expect(mockPublish.mock.calls.length).toBe(afterTransition);
  });

  /**
   * 게시 실패가 타이머를 막지 않는다(009 FR-020). 실패는 dirty로 남아 **다음 heartbeat가
   * 회복한다**(contracts/api.md §4).
   */
  it('실패하면 IDLE이어도 다음 heartbeat에 다시 시도한다', async () => {
    mockPublish.mockRejectedValue(new Error('네트워크'));

    render(<Harness />);
    await flush();
    expect(mockPublish).toHaveBeenCalledTimes(1);

    mockPublish.mockResolvedValue({});
    await advance(30_000);
    await flush();

    expect(mockPublish).toHaveBeenCalledTimes(2);
  });
});

describe('앱 전환 (게시 시점 ④)', () => {
  it('백그라운드로 갈 때와 돌아올 때 게시한다', async () => {
    const listeners: ((state: string) => void)[] = [];
    jest.spyOn(AppState, 'addEventListener').mockImplementation(((_: string, handler: never) => {
      listeners.push(handler);
      return { remove: jest.fn() };
    }) as never);

    render(<Harness />);
    await flush();

    await act(async () => {
      useReadingRoomFlowStore.getState().startFlow(BOOK);
    });
    await flush();
    mockPublish.mockClear();

    // heartbeat이 서기 전(30초 이내)에 시간이 조금 흐른다
    await advance(5_000);
    await flush();
    expect(mockPublish).not.toHaveBeenCalled();

    // 나가기 직전의 경과를 남긴다 — 이후 서버가 그 시각부터 이어 센다
    await act(async () => listeners.forEach((fn) => fn('background')));
    await flush();

    expect(mockPublish).toHaveBeenCalledWith(
      expect.objectContaining({ timerState: 'RUNNING', elapsedSeconds: 5 }),
    );
  });

  /**
   * 본문이 그대로면 보내지 않는다 — 백그라운드 전환이라고 무조건 요청하지 않는다.
   * `PAUSED`는 경과가 멈춰 있어 나갔다 들어와도 값이 같다.
   */
  it('보낼 것이 없으면 전환에도 보내지 않는다', async () => {
    const listeners: ((state: string) => void)[] = [];
    jest.spyOn(AppState, 'addEventListener').mockImplementation(((_: string, handler: never) => {
      listeners.push(handler);
      return { remove: jest.fn() };
    }) as never);

    render(<Harness />);
    await flush();

    await act(async () => {
      useReadingRoomFlowStore.getState().startFlow(BOOK);
      useReadingRoomFlowStore.getState().pauseTimer();
    });
    await flush();
    mockPublish.mockClear();

    await act(async () => listeners.forEach((fn) => fn('background')));
    await act(async () => listeners.forEach((fn) => fn('active')));
    await flush();

    expect(mockPublish).not.toHaveBeenCalled();
  });
});
