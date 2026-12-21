"""A blank national census is a source gap, never a zero or a carried stock."""
import copy
import unittest
import refresh_pipeline as pipeline


class UnpublishedIsolationCensus(unittest.TestCase):
    def test_explicit_gap_changes_provenance_without_substituting_a_census(self):
        promotion = copy.deepcopy(pipeline._SITREP_PROMOTIONS_BY_NUMBER[162])
        promotion['figures']['patients_en_isolement_hospitalisation'] = None
        promotion['figures']['not_published_fields'].append('patients_en_isolement_hospitalisation')
        note = pipeline._promotion_note(164, promotion)
        self.assertIn('patients en isolement-hospitalisation not published', note)
        self.assertIn('No zero, prior census or sum of provincial stocks is substituted', note)
        self.assertNotIn('publishes only the total isolation/CTE census', note)
        promotion['figures']['not_published_fields'].remove('patients_en_isolement_hospitalisation')
        with self.assertRaisesRegex(RuntimeError, 'missing integer figure'):
            pipeline._promotion_note(164, promotion)

    def test_a_census_withheld_for_a_source_conflict_is_not_called_unpublished(self):
        promotion = copy.deepcopy(pipeline._SITREP_PROMOTIONS_BY_NUMBER[162])
        promotion['figures']['patients_en_isolement_hospitalisation'] = None
        promotion['figures']['withheld_source_conflict_fields'] = ['patients_en_isolement_hospitalisation']
        note = pipeline._promotion_note(164, promotion)
        self.assertIn('patients en isolement-hospitalisation withheld (source conflict)', note)
        self.assertIn('conflicts with its own provincial census figures', note)
        self.assertIn('No zero, prior census or sum of provincial stocks is substituted', note)
        self.assertNotIn('does not publish a national isolation/CTE census', note)
        promotion['figures']['patients_en_isolement_hospitalisation'] = 651
        self.assertIn('patients en isolement-hospitalisation 651', pipeline._promotion_note(164, promotion))

    def test_withheld_census_uses_the_reviewed_reason_without_assuming_a_sum_mismatch(self):
        promotion = copy.deepcopy(pipeline._SITREP_PROMOTIONS_BY_NUMBER[219])
        note = pipeline._promotion_note(219, promotion)
        self.assertIn(promotion["figures"]["narrative"]["care_continuity"][0], note)
        self.assertIn("Bas-Uele movement report", note)
        self.assertNotIn("conflicts with its own provincial census figures", note)
        promotion["figures"]["narrative"]["care_continuity"] = []
        self.assertIn("due to a source conflict", pipeline._promotion_note(219, promotion))

    def test_existing_published_census_still_requires_an_integer(self):
        promotion = copy.deepcopy(pipeline._SITREP_PROMOTIONS_BY_NUMBER[162])
        for bad in [False, -0.5, '1108']:
            with self.subTest(value=bad):
                promotion['figures']['patients_en_isolement_hospitalisation'] = bad
                with self.assertRaisesRegex(RuntimeError, 'missing integer figure'):
                    pipeline._promotion_note(164, promotion)
