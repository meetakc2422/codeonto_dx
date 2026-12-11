import unittest
from unittest.mock import patch

from zomato import replies

GOOD = "Thank you for trying our truffle burger, Riya. We are pleased the fries arrived crisp and hope to cook for you again."


class ReplyRulesTests(unittest.TestCase):
    def test_sign_off_on_its_own_lines_with_the_brand(self):
        self.assertEqual(replies.with_sign_off(GOOD, "Warm regards,\nTeam {brand}", "Louis Burger"), GOOD + "\n\nWarm regards,\nTeam Louis Burger")
        self.assertEqual(replies.with_sign_off(GOOD, "", "Louis Burger"), GOOD)

    def test_stock_phrases_and_long_replies_are_rejected(self):
        self.assertTrue(replies.valid_reply(GOOD))
        self.assertFalse(replies.valid_reply("That cold burger completely breaks the heart of our kitchen crew. We hope to see you again soon."))
        self.assertFalse(replies.valid_reply(GOOD + " We look forward to it. Have a lovely week ahead."))

    def test_delivery_blame_only_on_whole_words(self):
        self.assertIsNone(replies.TRANSIT.search("no broccoli, only garlic toast with two pasta plates"))
        self.assertTrue(replies.TRANSIT.search("delivery was late and the box was crushed"))

    def test_delivery_orders_are_told_not_to_mention_a_table(self):
        delivery = replies.build_prompt({"author_name": "A", "rating": 2, "body": "burger missing", "order_id": "55"}, "", "")
        dine = replies.build_prompt({"author_name": "A", "rating": 2, "body": "slow service", "order_id": None}, "", "")
        self.assertIn("DELIVERY order", delivery)
        self.assertNotIn("DELIVERY order", dine)
        self.assertIn("Do not add a sign-off", delivery)

    def test_names(self):
        self.assertEqual([replies.first_name(n) for n in ("user_218144442", "krisha", "VINOD", "Arjun M.", "Guest", "Dr. Anita Rao", "Capt", "Mr Singh")],
                         ["", "Krisha", "Vinod", "Arjun", "", "Anita", "", "Singh"])
        p = replies.build_prompt({"author_name": "user_218144442", "rating": 5, "body": "Akshay served us really well"}, "", "")
        self.assertNotIn("user_218144442", p)
        self.assertIn("Akshay", p)

    def test_price_complaints_stand_by_the_price(self):
        p = replies.build_prompt({"author_name": "Vinod", "rating": 1, "body": "Very high cost. Ripoff is the word"}, "", "")
        self.assertIn("Do NOT apologise for the prices", p)
        p = replies.build_prompt({"author_name": "Vinod", "rating": 5, "body": "Lovely dimsum"}, "", "")
        self.assertNotIn("PRICE", p)

    def test_phrase_shared_by_recent_replies_is_caught(self):
        recent = "- Hi A, knowing the food was great brings encouragement to our team.\n- B, knowing the coffee brings encouragement to our team."
        self.assertEqual(replies.repeated_phrase("Rohit, the food brings encouragement to our team.", recent), "brings encouragement to our")
        self.assertEqual(replies.repeated_phrase("Rohit, thank you for the lovely words about the food.", recent), "")

    def test_stilted_and_copied_replies_are_rejected(self):
        self.assertFalse(replies.valid_reply("Hi Rohit, knowing the food was great brings encouragement to our team. We hope to see you again."))
        self.assertFalse(replies.valid_reply("Hi Ravi, thank you for taking the time to write. Good to know the biryani was to your liking, and we will share your words with the kitchen team."))
        self.assertTrue(replies.valid_reply("Hi Rohit, we are really happy the food was to your liking, and the cooks will be pleased to read this. Hope to see you again soon."))
        self.assertFalse(replies.valid_reply("Dear Shriya, thank you for the food, the service, and the blueberry smoothie. Do come again."))
        self.assertTrue(replies.valid_reply("We are sorry the meatballs were made of chicken and the sauce was not right. The kitchen has been told about it, and we hope you try us again."))

    def test_rating_only_reviews_never_guess_a_problem(self):
        p = replies.build_prompt({"author_name": "Ananya", "rating": 2, "body": "", "order_id": "55"}, "", "")
        self.assertIn("THIS REVIEW HAS NO TEXT", p)
        self.assertIn("would like to know what could have been better", p)
        self.assertNotIn("THIS REVIEW HAS NO TEXT", replies.build_prompt({"author_name": "A", "rating": 2, "body": "cold", "order_id": "55"}, "", ""))

    def test_word_after_the_greeting_is_lower_case(self):
        self.assertEqual(replies.tidy("Hello Deeksha, We are sorry.\nTruly."), "Hello Deeksha, we are sorry. Truly.")
        self.assertEqual(replies.tidy("Niharika Sharma, We regret it."), "Niharika Sharma, we regret it.")
        self.assertEqual(replies.tidy("We apologise, Arini, for it."), "We apologise, Arini, for it.")

    def test_asks_again_once_when_gemini_is_busy(self):
        with patch.object(replies, "_gemini_once", side_effect=[None, GOOD]) as call:
            self.assertEqual(replies.gemini("p"), GOOD)
        self.assertEqual(call.call_count, 2)
        with patch.object(replies, "_gemini_once", side_effect=[None, None, GOOD]):
            self.assertIsNone(replies.gemini("p"))


if __name__ == "__main__":
    unittest.main()
