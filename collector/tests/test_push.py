import unittest

from core import push


class FakeResp:
    def __init__(self, data, fail=False):
        self.data, self.fail = data, fail

    def raise_for_status(self):
        if self.fail:
            raise RuntimeError("503")

    def json(self):
        return {"data": self.data}


class Visibility(unittest.TestCase):
    def test_a_phone_sees_only_its_own_clients_outlets_and_a_manager_only_assigned_ones(self):
        admin = {"client_id": 1, "role": "admin", "outlet_ids": []}
        manager = {"client_id": 1, "role": "manager", "outlet_ids": [7]}
        self.assertTrue(push.sees(admin, 5, 1))
        self.assertFalse(push.sees(admin, 5, 2))      # another client's outlet
        self.assertTrue(push.sees(manager, 7, 1))
        self.assertFalse(push.sees(manager, 8, 1))    # not one of the manager's outlets
        self.assertFalse(push.sees({"client_id": 1, "role": "manager", "outlet_ids": None}, 7, 1))

    def test_item_names_compare_without_case_or_spacing(self):
        self.assertEqual(push._item_key("  Butter  CHICKEN "), push._item_key("butter chicken"))


class ExpoSending(unittest.TestCase):
    def test_messages_go_in_batches_of_100_and_tickets_come_back_in_order(self):
        sent = []

        def post(url, json, headers, timeout):
            sent.append(len(json))
            return FakeResp([{"status": "ok", "id": str(i)} for i in range(len(json))])
        tickets = push.expo_send([{"to": f"ExponentPushToken[{i}]"} for i in range(230)], post=post)
        self.assertEqual((sent, len(tickets)), ([100, 100, 30], 230))

    def test_a_failed_batch_marks_only_its_messages_failed(self):
        calls = iter([FakeResp([{"status": "ok"}] * 100), FakeResp([], fail=True)])
        tickets = push.expo_send([{}] * 150, post=lambda *a, **k: next(calls))
        self.assertEqual([t["status"] for t in tickets], ["ok"] * 100 + ["error"] * 50)

    def test_an_answer_of_the_wrong_length_is_not_trusted(self):
        tickets = push.expo_send([{}] * 3, post=lambda *a, **k: FakeResp([{"status": "ok"}]))
        self.assertEqual([t["status"] for t in tickets], ["error"] * 3)


if __name__ == "__main__":
    unittest.main()
