"""A run that dies halfway through sending must not make the next run repeat what already went out."""
import unittest
from contextlib import contextmanager
from unittest import mock

from core import notify


class Database:
    """Keeps alert_deliveries rows only when their transaction finishes, like the real one."""

    def __init__(self):
        self.saved = []

    @contextmanager
    def transaction(self):
        rows, cur = [], mock.MagicMock()

        def execute(sql, params=()):
            if "INSERT INTO alert_deliveries" in sql:
                rows.append((params[0], params[2], params[3], params[6]))  # recipient, kind, ref, status
            done = [{"recipient_id": a, "kind": b, "ref": c, "status": d, "n": 1} for a, b, c, d in self.saved]
            cur.fetchall.return_value = done if "FROM alert_deliveries WHERE ref" in sql else []
        cur.execute.side_effect = execute
        yield cur
        self.saved += rows


class CrashWhileSending(unittest.TestCase):
    def test_only_people_not_yet_told_are_told_by_the_next_run(self):
        base, sent = Database(), []
        people = [{"id": i, "client_id": 1, "client_name": "C", "channel": "email", "address": f"p{i}", **{f: True for f in notify.KIND_FIELD.values()}}
                  for i in (1, 2, 3)]

        def email(to, subject, lines):
            if to == "p2" and not any(t == "p2-crash" for t in sent):
                sent.append("p2-crash")
                raise RuntimeError("the server went down")
            sent.append(to)
        with mock.patch.object(notify.db, "transaction", base.transaction), mock.patch.object(notify, "_my_turn", return_value=True), \
             mock.patch.object(notify, "_events", return_value=[{"outlet_id": 5, "kind": "offline", "ref": "x1"}]), \
             mock.patch.object(notify, "_outlets", return_value={5: {"client_id": 1, "brand": "B"}}), \
             mock.patch.object(notify, "_recipients", return_value=people), mock.patch.object(notify, "_scope", return_value={5}), \
             mock.patch.object(notify, "_quiet", return_value=False), mock.patch.object(notify, "_email", side_effect=email), \
             mock.patch.object(notify, "_compose", return_value={"subject": "s", "lines": [], "params": [], "template": "t"}), \
             mock.patch.object(notify.push, "deliver", return_value={}), mock.patch.object(notify.log, "exception"):
            notify.send(("offline",))
            self.assertEqual(sent, ["p1", "p2-crash"])
            notify.send(("offline",))
            notify.send(("offline",))
        self.assertEqual(sent, ["p1", "p2-crash", "p2", "p3"])  # p1 once, everyone told


if __name__ == "__main__":
    unittest.main()
