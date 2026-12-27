"""Whether there's room for one more test (D-100). The load is always invented, so nothing here makes the computer busy."""

import argparse
import contextlib
import io
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
PATHS = [str(ROOT / "scripts"), str(ROOT / "xcode_turn"), str(ROOT)]
sys.path[:0] = PATHS

import crewcontrol  # noqa: E402
import heavy_run  # noqa: E402
import room  # noqa: E402
import room_report  # noqa: E402

PROFILE = str(ROOT / "examples" / "profile.toml")
# The queue with an invented load, which it reads from a file each time it looks.
QUEUE = '''import os, sys
sys.path[:0] = {paths!r}
import heavy_run, room
def invented():
    try:
        return (float(open({load!r}).read()),) * 3
    except ValueError:
        return (0.0,) * 3
os.getloadavg = invented
def unknown():
    raise OSError
if os.environ.get("NO_LOAD"):
    os.getloadavg = unknown
room.PUT_OFF, room.LOAD_WAIT, room.APART = {put_off}, {load_wait}, 0
sys.exit(heavy_run.main())
'''
QUIET, BUSY = 1, room.FULL + 15


def until(ready, seconds=20):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if ready():
            return True
        time.sleep(0.05)
    return False


class Folder(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.slots = self.home / ".crewcontrol" / "heavy"
        self.slots.mkdir(parents=True)
        (self.slots / room.SWITCH).touch()

    def answers(self):
        try:
            return [json.loads(line) for line in (self.slots / room.LOG).read_text().splitlines()]
        except OSError:
            return []

    def workspace(self, name):
        folder = self.home / "work" / name
        (folder / ".git").mkdir(parents=True, exist_ok=True)
        return folder

    def older(self, path, seconds):
        os.utime(path, (time.time() - seconds,) * 2)


class TheAnswer(Folder):
    """One question at a time, in this process, with an invented load and an invented clock."""

    def setUp(self):
        super().setUp()
        self.load, self.later = QUIET, 0
        real = time.time
        for name, value in (("load", lambda: self.load),):
            patch = mock.patch.object(room, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch.object(room.time, "time", lambda: real() + self.later)
        patch.start()
        self.addCleanup(patch.stop)

    def asking(self, name="app-1", **more):
        self.said = []
        return room.Asking(self.slots, name, tell=self.said.append, **more)

    def turn(self, asking, count=2, alone=False):
        place = heavy_run.Place(self.slots, count, alone)
        line = room.Line(self.slots / "line", asking.rank(), asking.asked, self.said.append)
        self.addCleanup(line.__exit__)
        self.addCleanup(place.let_go)
        return room.Turn(asking, place, line, alone)

    def ask(self, name="app-1", **more):
        """The answer to one run that asks once: its places, None when it waits, or the reason why not now."""
        asking = self.asking(name, **more)
        turn = self.turn(asking)
        try:
            found = turn()
        except room.NotNow as error:
            return str(error)
        finally:
            turn.line.__exit__()
        if found:
            asking.started()
            for one in found:
                one.close()
        return found

    def say(self, *words):
        with contextlib.redirect_stdout(io.StringIO()):
            return room.main(["--slots-dir", str(self.slots), *words])

    def forget_starts(self):
        for path in (self.slots / room.BEGAN).glob("*"):
            self.older(path, 1000)

    def test_a_quiet_computer_takes_everybody(self):
        self.assertTrue(self.ask())
        self.forget_starts()
        self.assertTrue(self.ask("review-7-judge"))

    def test_a_busy_one_puts_a_builder_off_and_lets_a_review_wait(self):
        self.load = BUSY
        self.assertIn(f"the load is {BUSY}", self.ask())
        self.assertIsNone(self.ask("review-7-judge"))
        self.assertIsNone(self.ask("anything", review=True))
        self.assertIsNone(self.ask(wait=True))

    def test_two_never_start_in_the_same_quiet_moment(self):
        self.load = room.FULL - 1       # still what the last minute was like
        self.assertTrue(self.ask())
        self.assertIn("has just begun", self.ask("app-2"))
        self.later = 180
        self.assertTrue(self.ask("app-2"))

    def test_a_builder_is_put_off_only_for_so_long(self):
        self.load = BUSY
        self.assertIn("load", self.ask())
        self.later = room.PUT_OFF - 60
        self.assertIn("load", self.ask())
        self.later = room.PUT_OFF + 1
        self.assertTrue(self.ask())
        self.assertIn("load", self.ask(), "its next test begins a new wait")

    def test_a_due_builder_goes_before_a_review_that_asked_later(self):
        self.load = BUSY
        self.ask()
        self.later = room.PUT_OFF + 1
        review = self.turn(self.asking("review-7-judge"))
        self.assertIsNone(review())
        builder = self.turn(self.asking())
        self.assertTrue(builder())
        self.assertFalse(review.line())
        builder.line.__exit__()
        self.assertTrue(review.line())

    def test_a_waiting_review_isnt_passed_by_any_number_of_builders(self):
        held = [heavy_run.take_slot(self.slots, 2) for _ in range(2)]
        review = self.turn(self.asking("review-7-judge"))
        self.assertIsNone(review())
        held.pop().close()
        for number in range(5):
            self.assertIn("ahead in the line", self.ask(f"app-{number}"))
        self.assertTrue(review())
        held.pop().close()

    def test_a_load_that_never_falls_holds_nobody_up_for_good(self):
        self.load = 500
        review = self.asking("review-7-judge")
        self.assertIn("500", review.too_busy())
        self.later = room.LOAD_WAIT + 1
        self.assertIsNone(review.too_busy())
        # The next ones know that waiting didn't help.
        after = self.asking("review-8-judge")
        self.assertIn("500", after.too_busy())
        self.later += room.SHORTLY + 1
        self.assertIsNone(after.too_busy())
        # Until somebody sees that it fell.
        self.load = QUIET
        self.assertIsNone(self.asking("review-9-judge").too_busy())
        self.load, last = 500, self.asking("review-9-judge")
        self.later += room.SHORTLY + 1
        self.assertIn("500", last.too_busy())

    def test_with_a_load_that_is_too_high_they_start_one_after_the_other(self):
        self.load, asking = 500, self.asking("review-7-judge")
        self.later = room.LOAD_WAIT + 1
        slot = self.slots / room.BEGAN / "slot-1"
        slot.parent.mkdir()
        slot.touch()
        os.utime(slot, (room.time.time() - 5,) * 2)
        self.assertIn("just begun", asking.too_busy())
        self.later += room.APART
        self.assertIsNone(asking.too_busy())

    def test_starts_of_others_hold_nobody_up_for_good(self):
        """A turn with pictures takes a place for each request, without standing in line."""
        self.load, asking = 500, self.asking("review-7-judge")
        self.later, began = room.LOAD_WAIT + 1, self.slots / room.BEGAN / "slot-1"
        began.parent.mkdir()
        waited = 0
        while True:
            began.touch()
            os.utime(began, (room.time.time() - 5,) * 2)
            if not asking.too_busy():
                break
            waited += 45
            self.later += 45
            self.assertLess(waited, room.APART_WAIT + 60)
        self.assertGreaterEqual(waited, room.APART_WAIT)

    def test_a_look_while_a_simulator_starts_is_no_start(self):
        self.load, gate = room.FULL - 1, heavy_run.take(self.slots / heavy_run.GATE)
        self.assertIsNone(self.ask("review-7-judge"))
        self.assertEqual(room.expected(self.slots), self.load)
        gate.close()
        self.assertTrue(self.ask("review-7-judge"))
        self.assertGreater(room.expected(self.slots), room.FULL)

    def test_the_next_step_of_a_check_goes_before_everybody(self):
        self.load = 500
        self.say("urgent", "APP-9")
        urgent, due = self.turn(self.asking("app-9")), self.turn(self.asking("review-8"))
        self.assertIsNone(due())
        self.later = room.PUT_OFF + 1       # the review has waited for long, too
        self.assertTrue(urgent.line() or due.line())
        self.assertTrue(self.ask("review-7", carries_on=True))
        step = self.turn(self.asking("review-7", carries_on=True))
        self.assertTrue(step.line())

    def test_with_a_lock_in_its_hand_it_stands_behind_nobody_who_only_waits_for_the_load(self):
        self.load = 500
        self.say("urgent", "APP-9")
        review, urgent = self.turn(self.asking("review-8")), self.turn(self.asking("app-9"))
        self.assertIsNone(review() or urgent())
        self.later = 5
        asking = self.asking("review-7")
        asking.holds = True
        holder = self.turn(asking)
        self.assertIsNone(holder())
        self.later += room.SHORTLY + 1
        self.assertIsNone(review() or urgent())
        self.assertTrue(holder.line())
        step = self.turn(self.asking("review-6", carries_on=True))
        self.assertTrue(step.line())        # only a step of a check under way goes before it
        self.assertFalse(holder.line())
        step.line.__exit__()
        self.assertTrue(holder())
        self.later = room.PUT_OFF + 60      # also when the others have waited for long
        self.assertTrue(holder.line())
        self.assertFalse(review.line() or urgent.line())
        self.assertTrue(holder.line())

    def test_with_the_seat_in_its_hand_it_is_first_in_the_apps_line(self):
        ranks, seat = [], open(os.devnull)
        self.addCleanup(seat.close)

        def app_lock(_lock, asking, _stopped):
            ranks.append(asking.rank())     # and no lock, as when it's stopped
        args = self.args(exclusive=True, holds=False, alone=False, settle=0, who="review-7", review=True, wait=False, ticket=None,
                         feature=None, carries_on=False, command=["true"])
        with mock.patch.object(heavy_run, "take_seat", lambda *_: seat), mock.patch.object(heavy_run, "take_app_lock", app_lock), \
                mock.patch.object(heavy_run.seat_module(), "clean"), mock.patch.object(heavy_run.seat_module(), "record"):
            heavy_run.take_turn(args, crewcontrol.load_profile(PROFILE), [])
        self.assertEqual(ranks, [room.HOLDS])

    def test_a_review_waits_for_the_load_before_it_takes_a_lock(self):
        self.load, asking, stopped = BUSY, self.asking("review-7-judge"), []
        waits = threading.Thread(target=room.wait_for_the_load, args=(asking, stopped))
        waits.start()
        self.assertTrue(until(lambda: self.said))
        self.assertTrue(waits.is_alive())
        self.assertTrue(room.somebody_waits(self.slots / "line"))       # a builder sees that somebody is ahead
        self.load = QUIET
        waits.join(10)
        self.assertFalse(waits.is_alive() or room.somebody_waits(self.slots / "line"))
        asking.holds = True
        self.load, self.later = BUSY, room.SHORTLY - 5
        self.assertTrue(asking.too_busy())
        self.later = room.SHORTLY + 1       # with a lock in its hand it doesn't wait for long
        self.assertIsNone(asking.too_busy())

    def test_an_unreadable_folder_means_off(self):
        with mock.patch.object(Path, "exists", side_effect=PermissionError):      # as before Python 3.13
            self.assertFalse(room.is_on(self.slots))

    def test_the_next_step_of_a_check_doesnt_wait_for_its_own_load(self):
        self.load = BUSY
        self.assertTrue(self.ask("review-7", carries_on=True))

    def test_what_is_urgent_goes_first_and_is_never_put_off(self):
        self.assertEqual(self.say("urgent", "APP-9", "--pr", "7"), 0)
        held = [heavy_run.take_slot(self.slots, 2) for _ in range(2)]
        review, builder = self.turn(self.asking("review-8-judge")), self.turn(self.asking("app-9"))
        self.assertIsNone(review())
        self.assertIsNone(builder())        # it waits in line
        held.pop().close()
        self.assertIsNone(review())
        self.assertTrue(builder())
        held.pop().close()
        self.assertTrue(self.asking("review-7-judge").urgent)
        self.assertFalse(self.asking("app-91").urgent or self.asking("review-71-judge").urgent)
        self.assertTrue(self.asking("other", ticket="APP-9").urgent)
        self.later = room.URGENT + 1
        self.assertFalse(self.asking("app-9").urgent)

    def test_nothing_is_urgent_any_more(self):
        self.say("urgent", "APP-9")
        self.say("urgent", "--none")
        self.assertEqual(room.pressing(self.slots), [])

    def test_one_that_runs_alone_lets_go_for_who_comes_first(self):
        other = heavy_run.take_slot(self.slots, 2)
        alone = self.turn(self.asking("review-7-judge"), alone=True)
        self.assertIsNone(alone())
        self.assertTrue(heavy_run.taken(self.slots / "slot-2.lock") or alone.place.held == [])
        other.close()
        self.say("urgent", "APP-9")
        urgent = self.turn(self.asking("app-9"), alone=True)
        urgent.line()
        self.assertIsNone(alone())
        self.assertEqual(alone.place.held, [])
        self.assertEqual(len(urgent()), 2)

    def test_whoever_holds_the_apps_lock_is_never_put_off_and_goes_before_who_holds_none(self):
        held = [heavy_run.take_slot(self.slots, 2) for _ in range(2)]
        asking = self.asking()
        asking.holds = True
        self.assertIsNone(self.turn(asking)())
        self.assertEqual(asking.rank(), room.HOLDS)
        [one.close() for one in held]

    def args(self, line="screen", **more):
        return argparse.Namespace(seat_dir=self.home / "seat", slots_dir=self.slots, line=line, places=2, xcode=True, **more)

    def test_a_builder_is_put_off_while_somebody_else_has_xcode(self):
        seat = heavy_run.seat_module()
        lock = self.home / "app.lock"
        with seat.take(self.home / "seat", "somebody else"):
            with self.assertRaisesRegex(room.NotNow, "Xcode"):
                heavy_run.before_the_locks(self.args(), self.asking(), lock, [])
            heavy_run.before_the_locks(self.args(), self.asking("review-7-judge"), lock, [])     # it goes and stands in line
        self.later = room.PUT_OFF + 1
        with seat.take(self.home / "seat", "somebody else"):
            heavy_run.before_the_locks(self.args(), self.asking(), lock, [])        # and so does one that is due

    def test_in_the_line_for_xcode_a_due_builder_stands_like_a_check(self):
        """Also one that becomes due while it stands there. Otherwise one check after the other could pass it."""
        lines, stopped = [], []

        def wait_for(_folder, line, _taking, stopped, _tell):
            lines.append(line)
            if line not in ("check", "urgent"):
                self.later = room.PUT_OFF + 1       # time goes by
                self.assertTrue(stopped)
                return None
            return "the seat"
        with mock.patch.object(heavy_run.seat_module(), "wait_for", wait_for), mock.patch.object(heavy_run, "say", self.fail):
            self.assertEqual(heavy_run.take_seat(self.args(), self.asking(wait=True), stopped), "the seat")
            self.assertEqual(lines, ["screen", "check"])
            self.assertEqual(heavy_run.take_seat(self.args(), self.asking("review-7-judge"), stopped), "the seat")
            self.assertEqual(lines, ["screen", "check", "check"])
            self.say("urgent", "APP-9", "--pr", "7")
            self.assertEqual(heavy_run.take_seat(self.args(), self.asking("review-7-judge"), stopped), "the seat")
            self.assertEqual(lines[3:], ["urgent"])

    def test_in_the_line_for_xcode_the_urgent_one_is_first_whenever_it_asked(self):
        seat, folder = heavy_run.seat_module(), self.home / "seat"
        first, order, waits = seat.take(folder, "somebody else"), [], []

        def stand(kind):
            with seat.wait_for(folder, kind, lambda: seat.take(folder, kind), [], pause=0.05):
                order.append(kind)
        for kind in ("screen", "check", "urgent"):
            waits.append(threading.Thread(target=stand, args=(kind,)))
            waits[-1].start()
            self.assertTrue(until(lambda: seat.waiting(folder) == len(waits)))
        first.close()
        [one.join(10) for one in waits]
        self.assertEqual(order, ["urgent", "check", "screen"])

    # what is broken, missing or damaged

    def test_a_computer_that_doesnt_say_its_load_has_only_places(self):
        self.load = None
        self.assertTrue(self.ask())
        with mock.patch.object(room.os, "getloadavg", side_effect=OSError):
            self.assertEqual(self.say("status"), 0)

    def test_damaged_notes_count_as_none(self):
        self.load = BUSY
        for damage in ("", "yesterday", "nan", "1e400", "-5", str(time.time() + 10 ** 6)):
            with self.subTest(damage):
                asking = self.asking()
                asking.note.parent.mkdir(exist_ok=True)
                asking.note.write_text(damage)
                self.assertIn("load", self.ask())
                self.assertAlmostEqual(self.asking().asked, time.time(), delta=5)
        for damage in ("", "[]", '{"names": "app-1", "until": 9e99}', '{"names": [1], "until": 1}', "{"):
            with self.subTest(damage):
                (self.slots / room.PRESSING).write_text(damage)
                self.assertFalse(self.asking().urgent)

    def test_without_a_note_of_the_first_time_a_builder_isnt_put_off(self):
        (self.slots / "put-off").write_text("a file where the folder should be")
        self.load = BUSY
        self.assertIsNone(self.ask())       # it waits, and that has an end

    def test_a_broken_line_or_a_mistake_in_here_leaves_the_places(self):
        (self.slots / "line").write_text("a file where the folder should be")
        self.assertTrue(self.ask())
        self.assertTrue(any("line can't be used" in one for one in self.said))
        with mock.patch.object(room.Asking, "too_busy", side_effect=RuntimeError):
            self.assertTrue(self.ask())
            held = [heavy_run.take_slot(self.slots, 2) for _ in range(2)]
            self.assertIsNone(self.ask("review-7"))       # and they still hold
            [one.close() for one in held]

    def test_a_line_that_somebody_keeps_locked_holds_nobody_up(self):
        (self.slots / "line").mkdir()
        lock = heavy_run.take(self.slots / "line" / "lock")
        began = time.monotonic()
        self.assertTrue(self.ask())
        self.assertLess(time.monotonic() - began, 15)
        lock.close()

    def test_starts_from_the_future_say_nothing(self):
        slot = self.slots / room.BEGAN / "slot-1"
        slot.parent.mkdir()
        slot.touch()
        self.older(slot, -10 ** 6)
        self.assertEqual(room.expected(self.slots, 3), 3)

    def test_a_log_that_cant_be_written_stops_nobody(self):
        (self.slots / room.LOG).mkdir()
        self.assertTrue(self.ask())

    def test_the_log_doesnt_grow_for_good(self):
        with mock.patch.object(room, "LOG_SIZE", 100):
            for _ in range(20):
                room.record(self.slots, answer="go")
        self.assertLess((self.slots / room.LOG).stat().st_size, 300)

    def test_a_place_of_nobody_or_of_somebody_who_sleeps_doesnt_count(self):
        folder = self.slots / "line"
        folder.mkdir()
        (folder / "0-1-1-1.wait").touch()
        held = heavy_run.take(folder / "0-2-2-2.wait")
        self.older(folder / "0-2-2-2.wait", room.ASLEEP + 5)
        self.assertTrue(self.ask())
        self.assertFalse((folder / "0-1-1-1.wait").exists())
        self.assertTrue((folder / "0-2-2-2.wait").exists())
        held.close()


class InTheQueue(Folder):
    """The whole of heavy_run.py, as the bots start it."""

    def setUp(self):
        super().setUp()
        self.set_load(QUIET)
        self.children = []
        self.addCleanup(self.end)

    def end(self):
        for child in self.children:
            if child.poll() is None:
                child.kill()
            child.communicate()

    def set_load(self, load):
        new = self.home / "load.new"
        new.write_text(str(load))
        new.replace(self.home / "load")

    def start(self, name, *options, command=("true",), put_off=900, load_wait=600):
        text = QUEUE.format(paths=PATHS, load=str(self.home / "load"), put_off=put_off, load_wait=load_wait)
        child = subprocess.Popen([sys.executable, "-c", text, PROFILE, *options, "--slots-dir", str(self.slots),
                                  "--seat-dir", str(self.home / "seat"), "--", *command], cwd=self.workspace(name),
                                 env={**os.environ, "HOME": str(self.home)}, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.children.append(child)
        return child

    def run_it(self, *rest, **more):
        child = self.start(*rest, **more)
        _, said = child.communicate(timeout=30)
        return child.returncode, said

    def forget_starts(self):
        for path in (self.slots / room.BEGAN).glob("*"):
            self.older(path, 1000)

    def in_line(self, count=1):
        return until(lambda: len(list((self.slots / "line").glob("*.wait"))) >= count)

    def test_not_now_has_its_own_exit_code_and_one_line_and_runs_nothing(self):
        self.set_load(BUSY)
        ran = self.home / "ran"
        code, said = self.run_it("app-1", command=("touch", str(ran)))
        self.assertEqual(code, room.NOT_NOW)
        self.assertEqual(len(said.strip().splitlines()), 1, said)
        self.assertTrue(said.startswith("heavy_run: not now, because the load is"), said)
        self.assertRegex(said, r"no test has failed.*--wait.*From \d\d:\d\d on")
        self.assertFalse(ran.exists())
        self.assertNotIn(room.NOT_NOW, (75, heavy_run.OUT_OF_TIME, 126, 127))

    def test_without_a_figure_for_the_load_the_command_runs_to_its_end(self):
        with mock.patch.dict(os.environ, {"NO_LOAD": "1"}):
            code, said = self.run_it("app-1", command=("/bin/sh", "-c", "exit 3"))
            self.assertEqual(code, 3, said)
            code, said = self.run_it("review-7-judge", "--alone")
        self.assertEqual(code, 0, said)

    def test_switched_off_nothing_changes_but_it_is_written_down(self):
        (self.slots / room.SWITCH).unlink()
        self.set_load(BUSY)
        code, said = self.run_it("app-1")
        self.assertEqual(code, 0)
        self.assertNotIn("tiny", said)
        self.assertEqual([(one["answer"], one["on"]) for one in self.answers()], [("go", False), ("over", False)])

    def test_the_log_says_who_and_why_but_never_what(self):
        self.run_it("app-1", command=("echo", "the-secret-word"))
        text = (self.slots / room.LOG).read_text()
        self.assertNotIn("secret", text)
        self.assertNotIn(str(self.home), text)
        self.assertNotIn("/", text)
        go, over = self.answers()
        self.assertEqual((go["who"], go["kind"], go["answer"], go["load"], go["waited"]), ("app-1", "builder", "go", QUIET, 0))
        self.assertEqual((over["answer"], over["code"], over["overloaded"]), ("over", 0, False))

    def test_a_failure_keeps_its_own_code(self):
        self.assertEqual(self.run_it("app-1", command=("/bin/sh", "-c", "exit 3"))[0], 3)

    def test_a_tiny_test_is_told_so(self):
        self.assertIn("so it's tiny", self.run_it("app-1")[1])
        self.forget_starts()
        self.assertNotIn("tiny", self.run_it("app-1", command=("false",))[1])
        self.forget_starts()
        self.assertNotIn("tiny", self.run_it("app-1", "--exclusive")[1])

    def test_a_builder_with_nothing_left_waits_and_the_review_still_goes_first(self):
        self.set_load(BUSY)
        order = self.home / "order"
        builder = self.start("app-1", "--wait", command=("/bin/sh", "-c", f"echo builder >> {order}"))
        self.assertTrue(self.in_line())
        review = self.start("review-7-judge", command=("/bin/sh", "-c", f"echo review >> {order}"))
        self.assertTrue(self.in_line(2))
        time.sleep(1.5)
        self.assertFalse(order.exists())
        self.set_load(QUIET)
        self.assertTrue(until(order.exists))
        self.forget_starts()        # or the builder would wait for the load that a review normally brings
        self.assertEqual((review.wait(30), builder.wait(30)), (0, 0))
        self.assertEqual(order.read_text().split(), ["review", "builder"])

    def test_a_builder_waits_only_so_long_with_a_load_that_never_falls(self):
        self.set_load(BUSY)
        self.assertEqual(self.run_it("app-1", put_off=3)[0], room.NOT_NOW)
        self.assertEqual(self.run_it("app-1", "--wait", put_off=3)[0], 0)

    def test_killed_or_stopped_in_the_line_it_holds_nobody_up(self):
        self.set_load(BUSY)
        first = self.start("review-7-judge")
        self.assertTrue(self.in_line())
        first.kill()
        first.wait()
        self.set_load(QUIET)
        self.assertEqual(self.run_it("app-1")[0], 0)
        self.set_load(BUSY)
        self.forget_starts()
        second = self.start("review-8-judge")
        self.assertTrue(self.in_line())
        os.kill(second.pid, signal.SIGSTOP)
        for path in (self.slots / "line").glob("*.wait"):
            self.older(path, room.ASLEEP + 5)
        self.set_load(QUIET)
        self.assertEqual(self.run_it("app-1")[0], 0)
        os.kill(second.pid, signal.SIGCONT)
        self.forget_starts()
        self.assertEqual(second.wait(30), 0)

    def test_stopped_while_it_waits_it_ends_and_leaves_nothing(self):
        self.set_load(BUSY)
        child = self.start("review-7-judge")
        self.assertTrue(self.in_line())
        child.terminate()
        self.assertEqual(child.wait(20), 128 + signal.SIGTERM)
        self.assertEqual(list((self.slots / "line").glob("*.wait")), [])

    def test_never_more_than_the_places(self):
        now, most = self.home / "now", self.home / "most"
        now.mkdir()
        most.mkdir()
        script = f'touch {now}/$$; n=$(ls {now} | wc -l); touch {most}/$((n)); sleep 0.3; rm {now}/$$'
        children = [self.start(f"review-{number}-judge", command=("/bin/sh", "-c", script)) for number in range(5)]
        end = time.monotonic() + 60
        while any(child.poll() is None for child in children) and time.monotonic() < end:
            self.forget_starts()
            time.sleep(0.1)
        self.assertEqual([child.wait(1) for child in children], [0] * 5)
        places = crewcontrol.load_profile(PROFILE).max_heavy_runs
        self.assertLessEqual(max(int(path.name) for path in most.iterdir()), places)

    def test_a_builder_that_needs_the_simulator_is_put_off_without_holding_it(self):
        self.set_load(BUSY)
        self.assertEqual(self.run_it("app-1", "--exclusive")[0], room.NOT_NOW)
        lock = self.home / ".crewcontrol" / "locks" / heavy_run.app_lock(crewcontrol.load_profile(PROFILE).repository).name
        self.assertFalse(heavy_run.taken(lock))
        self.set_load(QUIET)
        held = heavy_run.take(lock)
        code, said = self.run_it("app-1", "--exclusive")
        self.assertEqual(code, room.NOT_NOW)
        self.assertIn("simulator or screen", said)
        # A review waits for it, and gets it before a builder that waits too.
        review = self.start("review-7-judge", "--exclusive")
        line = room.app_line(lock)
        self.assertTrue(until(lambda: len(list(line.glob("*.wait"))) == 1))
        builder = self.start("app-2", "--exclusive", "--wait")
        time.sleep(1.5)
        self.assertEqual(len(list(line.glob("*.wait"))), 1)
        held.close()
        self.assertEqual(review.wait(30), 0)
        self.forget_starts()
        self.assertEqual(builder.wait(30), 0)

    def test_a_review_leaves_the_apps_lock_free_while_it_waits_for_the_load(self):
        self.set_load(BUSY)
        lock = self.home / ".crewcontrol" / "locks" / heavy_run.app_lock(crewcontrol.load_profile(PROFILE).repository).name
        review = self.start("review-7-judge", "--exclusive")
        self.assertTrue(self.in_line())
        self.assertFalse(heavy_run.taken(lock))
        self.set_load(QUIET)
        self.assertEqual(review.wait(30), 0)

    @unittest.skipIf(os.geteuid() == 0, "root may write anywhere")
    def test_a_folder_that_cant_be_used_doesnt_stop_the_tests(self):
        self.slots.chmod(0o500)
        self.addCleanup(self.slots.chmod, 0o700)
        for name in ("app-1", "review-7-judge"):
            code, said = self.run_it(name)
            self.assertEqual(code, 0, said)
            self.assertIn("runs without a place", said)

    def test_the_door_passes_the_new_options_on(self):
        import door
        for option in ("--review", "--wait"):
            request = {"script": "heavy_run.py", "arguments": [PROFILE, option, "--", "true"], "at": str(self.home), "variables": {}}
            self.assertIn(option, door.understood(json.dumps(request))[0])


class TheReport(Folder):
    def test_before_and_after(self):
        split = datetime(2026, 12, 27, 9, tzinfo=timezone.utc)
        app = self.home / "app"
        (app / ".crewcontrol" / "takeover").mkdir(parents=True)
        log = app / "pr-1.log"
        log.write_text("heavy_run: done (highest load 12, 10 cores)\nheavy_run: this computer was overloaded (highest load 500, 10 cores)\n")
        checks = [{"at": (split + timedelta(hours=hours)).isoformat(), "result": result, "waited": 60, "seconds": 600,
                   "score": str(app / f"pr-{number}.score.txt")}
                  for number, (hours, result) in enumerate(((-1, "overloaded"), (1, "success"), (2, "failure"), (400, "failure")), 1)]
        (app / ".crewcontrol" / "takeover" / "local-checks.jsonl").write_text("damaged\n" + "\n".join(map(json.dumps, checks)) + "\n[]\n")
        log = [{"at": split.isoformat(), "answer": "switched on"},
               *({"at": (split + timedelta(minutes=5)).isoformat(), "kind": "builder", **more} for more in (
                   {"answer": "not now", "load": 40}, {"answer": "go", "load": 12, "waited": 300},
                   {"answer": "over", "seconds": 60, "code": 1, "overloaded": True}))]
        for entry in log[2:]:
            entry["run"] = "one"
        (self.slots / room.LOG).write_text("\n".join(map(json.dumps, log)))
        with contextlib.redirect_stdout(io.StringIO()) as said:
            self.assertEqual(room_report.main([str(app), "--slots-dir", str(self.slots), "--json"]), 0)
        parts = json.loads(said.getvalue())["parts"]
        full, builders = parts["Full checks of the app"], parts["Runs of the builders"]
        self.assertEqual(full["full checks"], [1, 2])
        self.assertEqual(full["to be repeated, computer overloaded, %"], [100, 0])
        self.assertEqual(full["highest load, middle"], [500, None])
        self.assertEqual(full["minutes, middle"], [10, 10])
        self.assertEqual(builders['told "not now", for each run'], [None, 1])
        self.assertEqual(builders["failed on an overloaded computer, %"], [None, 100])
        self.assertEqual(builders["minutes from asking to start, longest"], [None, 5])
        with contextlib.redirect_stdout(io.StringIO()) as said:
            self.assertEqual(room_report.main([str(app), "--slots-dir", str(self.slots)]), 0)
        self.assertRegex(said.getvalue(), re.compile(r"full checks +1 +2$", re.MULTILINE))

    def test_only_time_with_the_gate_on_counts_as_after(self):
        """On for 3 hours, then off for 37 with slow runs. And 48 failures in 48 hours are as many as 3 in 3."""
        split, answers = datetime(2026, 12, 27, 9, tzinfo=timezone.utc), []

        def run(hour, waited, on, code=1):
            time = split + timedelta(hours=hour, minutes=30)
            mark = {"who": "app-1", "kind": "builder", "on": on, "run": str(hour), "load": 90 if not on else 10}
            answers.append((time, {"answer": "go", "waited": waited, **mark}))
            answers.append((time, {"answer": "over", "seconds": 60, "code": code, **mark}))
        for hour in range(-48, 0):
            run(hour, 600, False)
        answers.append((split, {"answer": "switched on"}))
        for hour in range(3):
            run(hour, 60, True)
        answers.append((split + timedelta(hours=3), {"answer": "switched off"}))
        for hour in range(3, 40):
            run(hour, 1200, False)
        checks = [(split + timedelta(hours=hours), {"result": "success", "seconds": 600}) for hours in (-5, .1, 1, 3.1, 20)]
        parts = room_report.report(answers, checks, split, 48)
        builders = parts["Runs of the builders"]
        self.assertEqual(builders["minutes from asking to start, middle"], [10, 1])
        self.assertEqual(builders["load at the start, middle"], [90, 10])
        self.assertEqual(builders["hours with data"], [48, 3])
        self.assertEqual((builders["runs an hour"], builders["failed, %"]), ([1, 1], [100, 100]))
        # One check began before the switch and one ended after it. Both belong to no side.
        self.assertEqual(parts["Full checks of the app"]["full checks"], [1, 1])

    def test_the_steps_of_a_check_are_one_run(self):
        entries = []
        for check in range(10):
            for step, waited in enumerate((600, 0, 0)):
                mark = {"who": f"review-{check}", "kind": "review", "run": f"{check}-{step}", "carries_on": step > 0}
                entries.append((None, {"answer": "go", "waited": waited, "load": 10, **mark}))
                entries.append((None, {"answer": "go", "waited": 0, "who": "review-x", "run": f"x{check}{step}"}))     # beside it
                entries.append((None, {"answer": "over", "seconds": 60, "code": int(step == 2 and check == 0), **mark}))
        found = [one for one in room_report.whole_runs(entries) if one["load"]]
        self.assertEqual([one["waited"] for one in found], [600] * 10)
        self.assertEqual([one["seconds"] for one in found], [180] * 10)
        self.assertEqual([one["failed"] for one in found], [True] + [False] * 9)

    def test_the_load_of_a_repeated_check_isnt_lost(self):
        log, now = self.home / "pr-1.log", datetime.now(timezone.utc)
        log.write_text("heavy_run: done (highest load 20, 10 cores)\n")
        score = str(self.home / "pr-1.score.txt")
        old = [(now, {"score": score, "result": "overloaded"}), (now, {"score": score, "result": "success"})]
        name = f"checks with a load of {heavy_run.BUSY} or more, %"
        found = room_report.full_checks(room_report.with_logs(old))
        self.assertEqual((found["highest load, middle"], found[name]), (20, 50))
        new = [(now, {**old[0][1], "highest": 300}), (now, {**old[1][1], "highest": 20})]
        self.assertEqual(room_report.full_checks(room_report.with_logs(new))["highest load, worst tenth"], 300)

    def test_never_switched_on(self):
        with contextlib.redirect_stderr(io.StringIO()) as said:
            self.assertEqual(room_report.main(["--slots-dir", str(self.slots)]), 1)
        self.assertIn("--split", said.getvalue())


class TheRules(unittest.TestCase):
    """What the bots read reaches them with the merge, so what is new has to say that it counts only while the gate is on."""

    def test_a_merge_alone_changes_no_rule(self):
        worker = (ROOT / "bots/shared/worker.md").read_text()
        today, new = worker.split("**While the gate for tests is on,**")
        self.assertIn("**Anything heavy goes through the queue:** building the app or a whole package, starting a simulator or a "
                      "browser, a UI test, or a whole test folder.", today)
        for word in ("not now", "--wait", "tiny", "very test goes"):
            self.assertNotIn(word, today)
        switch = "~/" + str((heavy_run.SLOTS_DIR / room.SWITCH).relative_to(Path.home()))
        self.assertIn(switch, new.split("\n\n")[0])
        for name in ("reviewer/judge.md", "release/set-up.md", "project-manager/SOUL.md"):
            with self.subTest(name):
                text = (ROOT / "bots" / name).read_text()
                self.assertIn(switch, text)
                for line in text.splitlines():
                    if re.search(r"very (other )?test (goes|does)|called tiny|room\.py urgent", line):
                        self.assertIn(switch, line)


if __name__ == "__main__":
    unittest.main()
