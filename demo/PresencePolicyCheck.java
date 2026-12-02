// Prepared for code review in 2026-12. Not a production module or an original test file.
// toItem/elapsedOf are copied from the pinned source, with DTO qualification only.
import java.time.Duration;
import java.time.Instant;

public class PresencePolicyCheck {
  static final int MAX_ELAPSED_SECONDS = 86_400; // Historical 2026-08-10 limit.
interface RoomPresenceRow {
  Long getUserId();
  Long getRoomMemberId();
  String getDisplayName();
  String getTimerState();
  Long getBookId();
  String getBookTitle();
  String getBookAuthor();
  String getBookPublisher();
  String getBookCoverImageUrl();
  Integer getElapsedSeconds();
  Instant getLastSeenAt();
}
private PresenceDtos.RoomPresenceItem toItem(RoomPresenceRow row, Long viewerId, Instant now) {
    TimerState stored =
        row.getTimerState() == null ? null : TimerState.valueOf(row.getTimerState());

    boolean hasBook = row.getBookId() != null;

    TimerState timerState =
        (stored == null || stored == TimerState.IDLE || !hasBook) ? TimerState.IDLE : stored;

    boolean isMe = viewerId.equals(row.getUserId());
    if (timerState == TimerState.IDLE) {
      return new PresenceDtos.RoomPresenceItem(
          String.valueOf(row.getRoomMemberId()),
          row.getDisplayName(),
          isMe,
          timerState,
          null,
          null);
    }

    return new PresenceDtos.RoomPresenceItem(
        String.valueOf(row.getRoomMemberId()),
        row.getDisplayName(),
        isMe,
        timerState,
        new PresenceDtos.BookView(
            String.valueOf(row.getBookId()),
            row.getBookTitle(),
            row.getBookAuthor(),
            row.getBookPublisher(),
            row.getBookCoverImageUrl()),
        elapsedOf(row, timerState, now));
  }

private int elapsedOf(RoomPresenceRow row, TimerState timerState, Instant now) {
    int stored = row.getElapsedSeconds() == null ? 0 : row.getElapsedSeconds();
    if (timerState != TimerState.RUNNING) {
      return stored;
    }
    long flowed = Duration.between(row.getLastSeenAt(), now).getSeconds();
    return (int) Math.min((long) stored + Math.max(flowed, 0L), MAX_ELAPSED_SECONDS);
  }
  static RoomPresenceRow row(String state, Long book, int elapsed, long age) {
    Instant now = Instant.parse("2026-08-10T00:00:00Z");
    return new RoomPresenceRow() {
      public Long getUserId() { return 1L; }
      public Long getRoomMemberId() { return 10L; }
      public String getDisplayName() { return "sample-reader"; }
      public String getTimerState() { return state; }
      public Long getBookId() { return book; }
      public String getBookTitle() { return "Sample Book"; }
      public String getBookAuthor() { return "Sample Author"; }
      public String getBookPublisher() { return "Sample Publisher"; }
      public String getBookCoverImageUrl() { return "https://example.com/cover.png"; }
      public Integer getElapsedSeconds() { return elapsed; }
      public Instant getLastSeenAt() { return now.minusSeconds(age); }
    };
  }
  static void check(boolean condition, String description) {
    if (!condition) throw new AssertionError(description);
    System.out.println("PASS " + description);
  }
  public static void main(String[] args) {
    PresencePolicyCheck p = new PresencePolicyCheck();
    Instant now = Instant.parse("2026-08-10T00:00:00Z");
    var stale = p.toItem(row("RUNNING", 2L, 600, 91), 1L, now);
    check(stale.timerState() == TimerState.RUNNING && stale.book() != null, "91 seconds does not expire reading");
    check(p.toItem(row("RUNNING",2L,600,86400),1L,now).timerState() == TimerState.RUNNING, "one day does not expire reading");
    var paused = p.toItem(row("PAUSED",2L,300,91),1L,now);
    check(paused.timerState() == TimerState.PAUSED && paused.elapsedSeconds() == 300, "paused time remains frozen");
    check(p.toItem(row("RUNNING",2L,600,200),1L,now).elapsedSeconds() == 800, "running time advances on server");
    var missing = p.toItem(row("RUNNING",null,600,91),1L,now);
    check(missing.timerState() == TimerState.IDLE && missing.book() == null && missing.elapsedSeconds() == null, "missing book hides reading fields");
    var idle = p.toItem(row("IDLE",2L,600,200),1L,now);
    check(idle.timerState() == TimerState.IDLE && idle.book() == null && idle.elapsedSeconds() == null, "explicit idle clears exposed state");
    check(p.toItem(row("RUNNING",2L,600,-10),1L,now).elapsedSeconds() == 600, "negative clock delta does not reduce elapsed time");
    check(p.toItem(row("RUNNING",2L,600,86400),1L,now).elapsedSeconds() == 86400, "historical 24-hour cap is preserved, not silently fixed");
  }
}
