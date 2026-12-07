import copy
import unittest

import plaincard as pc

M = pc.DEFAULT_MESSAGES


class TestPlaincard(unittest.TestCase):
    def test_frequency_statements(self):
        self.assertEqual(pc.frequency_statement(0.31, M), "About 3 in 10 people with a similar record miss the next visit.")
        self.assertEqual(pc.frequency_statement(0.02, M), "Fewer than 1 in 10 people with a similar record miss the next visit.")
        self.assertIn("About 9 in 10", pc.frequency_statement(0.94, M))
        self.assertIn("About 10 in 10", pc.frequency_statement(0.97, M))

    def test_barrier_matching(self):
        found = pc.match_barriers(["has_ride = no", "insured = no"], M)
        self.assertEqual([b["label"] for b in found],
                         ["Getting to the visit may be hard.", "Health coverage may have ended or changed."])
        self.assertEqual(pc.match_barriers(["", "age is high (44)"], M), [M["fallback"]])
        # the same barrier is not listed twice
        self.assertEqual(len(pc.match_barriers(["has_ride = no", "miles_to_clinic is high (70)"], M)), 1)

    def test_cards_sorted_and_filtered(self):
        rows = [{"id": "a", "risk": "0.2", "reason_1": ""}, {"id": "b", "risk": "0.7", "reason_1": "has_ride = no"},
                {"id": "c", "risk": "0.4", "reason_1": "prior_missed is high (3)"}]
        cards = pc.build_cards(rows, "id", "risk", ["reason_1"], M, min_risk=0.3)
        self.assertEqual([c["id"] for c in cards], ["b", "c"])
        self.assertEqual(cards[1]["barriers"][0]["label"], "Earlier visits were missed.")
        self.assertEqual(len(pc.build_cards(rows, "id", "risk", ["reason_1"], M, min_risk=0.0, limit=1)), 1)
        with self.assertRaises(ValueError):
            pc.build_cards([{"id": "x", "risk": "1.4"}], "id", "risk", [], M)

    def test_default_wording_passes_its_own_checks(self):
        self.assertEqual(pc.check_messages(M), [])

    def test_checks_catch_labels_and_hard_wording(self):
        bad = copy.deepcopy(M)
        bad["opening"] = "Hello, our model flagged you as high risk."
        bad["closing"] = "Notwithstanding prior correspondence, comprehensive documentation requirements necessitate verification."
        probs = pc.check_messages(bad)
        self.assertTrue(any("'high risk'" in p for p in probs))
        self.assertTrue(any("'flagged'" in p for p in probs))
        self.assertTrue(any(p.startswith("closing: reading grade") for p in probs))

    def test_reading_grade_orders_texts(self):
        self.assertLess(pc.reading_grade("We can help you get a ride."),
                        pc.reading_grade("Transportation assistance availability necessitates preliminary authorization."))

    def test_markdown(self):
        md = pc.cards_markdown([pc.make_card("C1", 0.5, ["has_ride = no"], M, worker="Ana", program="Family Planning")])
        self.assertIn("## C1", md)
        self.assertIn("Hello, this is Ana from Family Planning.", md)


if __name__ == "__main__":
    unittest.main()
