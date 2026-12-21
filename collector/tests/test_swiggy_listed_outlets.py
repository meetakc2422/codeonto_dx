import unittest

from swiggy.reviews import listed_outlets


class ListedOutlets(unittest.TestCase):
    def test_records_as_the_session_file_keeps_them(self):
        creds = {"outlets": [{"rest_id": 1059895, "rest_name": "Greedy's", "area_name": "Dwarka"}, {"rest_id": "55987", "rest_name": "Drums"}]}
        self.assertEqual(listed_outlets(creds), {"1059895", "55987"})

    def test_plain_ids_from_older_session_files(self):
        self.assertEqual(listed_outlets({"outlets": [1059895, "55987"]}), {"1059895", "55987"})

    def test_no_list_means_no_ids(self):
        self.assertEqual(listed_outlets({}), set())
        self.assertEqual(listed_outlets({"outlets": []}), set())

    def test_an_id_is_never_matched_against_a_whole_record(self):
        self.assertNotIn("{'rest_id': 55987}", listed_outlets({"outlets": [{"rest_id": 55987}]}))


if __name__ == "__main__":
    unittest.main()
