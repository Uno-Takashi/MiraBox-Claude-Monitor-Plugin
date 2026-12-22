"""The snapshot use case and the shared monitor (application.snapshot, application.monitor)."""

import threading

from claude_monitor.application import monitor as monitor_module
from claude_monitor.application import snapshot
from claude_monitor.application.monitor import POLL_KEY, UsageMonitor
from claude_monitor.application.ports import InboxContents, NullLog
from claude_monitor.domain.readings import FIVE_HOUR, MOD, STATUS_LINE
from tests.application.fakes import FakeClock, FakeInbox, HeldJobs, ListLog, ManualScheduler, run_now
from tests.factories import NOW, mod_reading, reading


def test_a_snapshot_of_the_readings():
    rs = (reading("a", at=NOW - 30, context_percent=20, cost_usd=1.0), mod_reading("b", "waiting", at=NOW - 3))
    snap = snapshot.build(InboxContents(rs, True, "here"), NOW, NOW - 1000)
    assert snap.configured and snap.location == "here" and snap.now == NOW
    assert snap.windows[FIVE_HOUR].window.percent == 42 and snap.context.session_id == "a"
    assert snap.today.cost_usd == 1.0 and snap.sessions.waiting == 1
    assert snap.last_seen == {STATUS_LINE: NOW - 30, MOD: NOW - 3} and snap.has_readings


def test_waiting_sessions_are_unanswered_until_acknowledged():
    waiting = InboxContents((mod_reading("b", "waiting", since=NOW - 40),))
    snap = snapshot.build(waiting, NOW, 0)
    assert snap.unanswered and snap.sessions.waiting_keys == {f"b@{NOW - 40}"}
    assert not snapshot.build(waiting, NOW, 0, acknowledged=snap.sessions.waiting_keys).unanswered
    again = InboxContents((mod_reading("b", "waiting", since=NOW - 5),))  # the same session waits again
    assert snapshot.build(again, NOW, 0, acknowledged=snap.sessions.waiting_keys).unanswered
    assert not snapshot.build(InboxContents(()), NOW, 0).unanswered
    assert not snapshot.Snapshot().has_readings


def test_acknowledging_does_not_compare_clocks():
    """The mod's clock may be hours off the plugin's: a wait it dates in the future is still acknowledged."""
    future = InboxContents((mod_reading("b", "waiting", since=NOW + 7200),))
    m = UsageMonitor(FakeInbox(*future.readings), FakeClock(), run_in_background=run_now)
    m.refresh()
    assert m.snapshot().unanswered
    m.acknowledge()
    m.refresh()
    assert not m.snapshot().unanswered


def test_read_uses_the_inbox_and_the_clock():
    snap = snapshot.read(FakeInbox(reading()), FakeClock(NOW + 5))
    assert snap.now == NOW + 5 and FIVE_HOUR in snap.windows


def make(inbox=None, runner=run_now, log=None):
    return UsageMonitor(inbox or FakeInbox(reading()), FakeClock(), run_in_background=runner, log=log)


def test_the_first_subscriber_starts_polling_and_the_last_stops_it():
    m = make()
    sched = ManualScheduler()
    seen_a, seen_b = [], []
    m.subscribe("a", seen_a.append, sched)
    assert POLL_KEY in sched.intervals and sched.intervals[POLL_KEY][0] == 2000
    assert len(seen_a) == 2 and not seen_a[0].has_readings and seen_a[1].has_readings  # empty, then read
    m.subscribe("b", seen_b.append, sched)
    assert len(seen_b) == 1 and seen_b[0].has_readings and m.subscribers == ("a", "b")
    sched.tick()
    assert len(seen_a) == 3 and len(seen_b) == 2  # every poll publishes (times move on)
    m.unsubscribe("a")
    assert POLL_KEY in sched.intervals
    m.unsubscribe("b")
    m.unsubscribe("never")
    assert sched.cleared == [POLL_KEY] and m.subscribers == ()


def test_a_read_under_way_is_not_started_twice():
    held = HeldJobs()
    inbox = FakeInbox(reading())
    m = make(inbox, runner=held)
    m.refresh()
    m.refresh()
    assert len(held.jobs) == 1
    held.run()
    assert inbox.reads == 1 and m.snapshot().has_readings
    m.refresh()
    assert len(held.jobs) == 1


def test_a_failing_read_keeps_the_last_snapshot_and_is_logged_once():
    log = ListLog()
    inbox = FakeInbox(reading())
    m = make(inbox, log=log)
    m.refresh()
    inbox.error = OSError("gone")
    m.refresh()
    m.refresh()
    assert m.snapshot().has_readings
    assert log.lines == [("warning", "cannot read the inbox: OSError('gone')")]
    inbox.error = None
    m.refresh()
    inbox.error = OSError("gone")
    m.refresh()
    assert len(log.lines) == 2  # logged again after a good read


def test_acknowledging_marks_the_waits_seen_even_across_a_read_under_way():
    held = HeldJobs()
    inbox = FakeInbox(mod_reading("b", "waiting", since=NOW - 40))
    m = make(inbox, runner=held)
    seen = []
    m.subscribe("a", seen.append, ManualScheduler())
    held.run()
    assert seen[-1].unanswered
    m.refresh()  # a read starts before the press...
    m.acknowledge()
    assert not seen[-1].unanswered
    held.run()  # ...and finishes after it
    assert not seen[-1].unanswered and seen[-1].acknowledged == {f"b@{NOW - 40}"}


def test_a_press_during_a_read_is_kept():
    m = None
    press = False

    class PressedWhileReading(FakeInbox):
        def read(self):
            if press:
                m.acknowledge()  # the person presses the key while the inbox is being read
            return super().read()

    m = make(PressedWhileReading(mod_reading("b", "waiting", since=NOW - 40)))
    m.refresh()
    assert m.snapshot().unanswered
    press = True
    m.refresh()  # began before the press: its snapshot gets the press anyway
    assert m.snapshot().acknowledged == {f"b@{NOW - 40}"} and not m.snapshot().unanswered


def test_the_acknowledged_waits_stay_bounded():
    m = make(FakeInbox(mod_reading("b", "waiting", since=NOW - 40)))
    m._acknowledged = frozenset(str(n) for n in range(1000))
    m.refresh()
    m.acknowledge()
    assert m.snapshot().acknowledged == {f"b@{NOW - 40}"}


def test_the_null_log_drops_everything():
    log = NullLog()
    log.info("a")
    log.warning("b")
    log.error("c")


def test_a_subscriber_that_raises_is_logged_and_skipped():
    log = ListLog()
    m = make(log=log)

    def broken(snap):
        raise ValueError("cannot draw")

    good = []
    m.subscribe("bad", broken, ManualScheduler())
    m.subscribe("good", good.append, ManualScheduler())
    assert good and any(line[1].startswith("showing bad") for line in log.lines)

    class BrokenLog(NullLog):
        def error(self, message):
            raise RuntimeError("log down")

    quiet = make(log=BrokenLog())
    quiet.subscribe("bad", broken, ManualScheduler())  # neither the subscriber nor the log stops it


def test_the_default_task_runner_uses_a_thread():
    done = threading.Event()
    monitor_module.start_thread(done.set)
    assert done.wait(2)
