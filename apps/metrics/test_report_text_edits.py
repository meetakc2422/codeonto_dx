"""The export box can change the PDF's written text: the overview, the next steps and a note, in the person's own words."""

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient

from apps.masters.models import Industry
from apps.outlets.models import Brand, Client

from .report import apply_text_edits

AUTO = {"overview": ["Sales rose 12%."], "recommendations": [{"title": "Cut cancellations", "detail": "They cost 2% of sales.", "level": "High"}]}


class TextEditTests(SimpleTestCase):
    def edited(self, edits, data=None):
        data = {k: list(v) for k, v in (AUTO if data is None else data).items()}
        apply_text_edits(data, edits)
        return data

    def test_own_wording_replaces_the_automatic_text(self):
        d = self.edited({"overview": ["Sales rose 12%, mostly in Dwarka.", "  "], "recommendations": [{"title": "Push the new menu", "detail": "Launch on the 5th.", "level": "Low"}]})
        self.assertEqual(d["overview"], ["Sales rose 12%, mostly in Dwarka."])  # an empty box is dropped
        self.assertEqual(d["recommendations"], [{"title": "Push the new menu", "detail": "Launch on the 5th.", "level": "Low"}])

    def test_a_part_left_out_of_the_edits_stays_automatic_and_an_empty_list_removes_it(self):
        self.assertEqual(self.edited({"overview": []}), {"overview": [], "recommendations": AUTO["recommendations"]})

    def test_the_note_goes_at_the_end_of_the_overview(self):
        d = self.edited({"note": "Shut on 1 Nov for Diwali\nreopened on the 2nd"})
        self.assertEqual(d["overview"][-1], "<b>Note:</b> Shut on 1 Nov for Diwali<br/>reopened on the 2nd")

    def test_typed_text_cannot_change_the_pdf_markup(self):
        d = self.edited({"overview": ["<font size=40>Big</font> & bold"], "recommendations": [{"title": "<b>x</b>", "detail": "", "level": "Urgent"}]})
        self.assertEqual(d["overview"], ["&lt;font size=40&gt;Big&lt;/font&gt; &amp; bold"])
        self.assertEqual((d["recommendations"][0]["title"], d["recommendations"][0]["level"]), ("&lt;b&gt;x&lt;/b&gt;", "Medium"))

    def test_a_part_not_in_the_report_stays_out(self):
        d = self.edited({"overview": ["Mine"], "note": "n"}, data={"recommendations": AUTO["recommendations"]})
        self.assertEqual(d["overview"], ["<b>Note:</b> n"])  # the overview was left out: only the note shows
        self.assertNotIn("overview", self.edited({"overview": ["Mine"]}, data={}))

    def test_rubbish_is_ignored(self):
        self.assertEqual(self.edited("not a dict"), AUTO)
        self.assertEqual(self.edited({"recommendations": ["text", {"title": " ", "detail": ""}]})["recommendations"], [])


class EditedPdfTests(TestCase):
    def setUp(self):
        self.brand = Brand.objects.create(client=Client.objects.create(name="T"), name="Report Brand", industry=Industry.objects.first())
        self.api = APIClient()
        self.api.force_authenticate(get_user_model().objects.create_user("ops", password="x", is_staff=True))

    def test_a_pdf_with_edited_text_builds_and_get_still_works(self):
        url = f"/api/brands/{self.brand.id}/report/pdf?start=2026-11-01&end=2026-11-30&modules=overview,recommendations"
        r = self.api.post(url, {"text": {"overview": ["Our own words"], "recommendations": [], "note": "A note"}}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.content.startswith(b"%PDF"))
        self.assertTrue(self.api.get(url).content.startswith(b"%PDF"))

    def test_the_compact_layout_takes_it_too(self):
        r = self.api.post(f"/api/brands/{self.brand.id}/report/pdf?start=2026-11-01&end=2026-11-30&layout=compact&modules=overview,recommendations",
                          {"text": {"overview": ["Short"], "note": "n"}}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.content.startswith(b"%PDF"))
