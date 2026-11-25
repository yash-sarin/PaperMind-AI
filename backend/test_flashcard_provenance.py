import unittest

from app.services.flashcard_validation_service import verified_flashcard_sources


class FlashcardProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.excerpt = "For Informer, the optimizer's learning rate is 1e−4."
        self.chunks = [{
            "filename": "informer.pdf",
            "page": 5,
            "chunk_number": 2,
            "text": "Training setup.\n" + self.excerpt,
        }]
        self.card = dict(question="What is the optimizer learning rate for Informer?", answer="1e-4",
                         page=5, chunk_number=2, supporting_excerpt=self.excerpt.replace("−", "-"))

    def test_citation_uses_the_matched_index_coordinates_and_normalized_quote(self):
        sources = verified_flashcard_sources(self.card, self.chunks)
        self.assertEqual([(s.filename, s.page, s.chunk_number) for s in sources], [("informer.pdf", 5, 2)])
        self.assertEqual(sources[0].excerpt, self.excerpt.replace("−", "-"))

    def test_missing_and_invalid_coordinates_are_never_guessed(self):
        for invalid in (None, 0, -1, 8, True, [5], "²"):
            with self.subTest(invalid=invalid):
                self.assertEqual(verified_flashcard_sources(dict(self.card, page=invalid), self.chunks), [])
        self.assertEqual(verified_flashcard_sources(dict(self.card, chunk_number=99), self.chunks), [])
        self.assertEqual(verified_flashcard_sources(dict(self.card, filename="other.pdf"), self.chunks), [])

    def test_paraphrased_quote_missing_answer_or_unrelated_subject_are_uncited(self):
        for card in (
            dict(self.card, supporting_excerpt=None),
            dict(self.card, supporting_excerpt=self.excerpt.replace("optimizer", "training")),
            dict(self.card, answer="1e-6"),
            dict(self.card, question="What is the optimizer learning rate for Reformer?"),
            dict(self.card, question="What is the sequence input length?"),
        ):
            with self.subTest(card=card):
                self.assertEqual(verified_flashcard_sources(card, self.chunks), [])

    def test_negation_and_competing_quantities_are_uncited(self):
        for template in (
            "For Informer, the optimizer learning rate is not 1e-4.",
            "For Informer, the optimizer learning rate can be 1e-4 or 1e-5.",
            "For Informer, the optimizer learning rate is 11e-4.",
        ):
            with self.subTest(template=template):
                chunks = [dict(self.chunks[0], text=template)]
                self.assertEqual(verified_flashcard_sources(dict(self.card, supporting_excerpt=template), chunks), [])

    def test_same_answer_for_different_dataset_is_not_evidence(self):
        quote = "The validation batch size for ETTh1 is 32 samples."
        chunks = [dict(self.chunks[0], text=quote)]
        card = dict(self.card, question="What is the validation batch size for ETTh1?",
                    answer="32", supporting_excerpt=quote)
        self.assertEqual(len(verified_flashcard_sources(card, chunks)), 1)
        self.assertEqual(verified_flashcard_sources(
            dict(card, question=card["question"].replace("ETTh1", "ETTh2")), chunks,
        ), [])

    def test_quote_that_clips_away_a_negation_is_not_evidence(self):
        quote = "the optimizer learning rate for Informer is 1e-4."
        chunks = [dict(self.chunks[0], text="It is false that " + quote)]
        self.assertEqual(verified_flashcard_sources(
            dict(self.card, supporting_excerpt=quote), chunks,
        ), [])

    def test_boolean_index_coordinate_is_not_a_pdf_page(self):
        chunks = [dict(self.chunks[0], page=True)]
        self.assertEqual(verified_flashcard_sources(dict(self.card, page=1), chunks), [])

    def test_live_page_13_quotes_without_model_scope_remain_uncited(self):
        cases = [
            (
                "What is the dimension of multi-head attention’s output?", "512",
                "the dimension of multi-head attention's output is set as 512.",
                "For Informer, the layer of en-\ncoder is chosen from {6, 4, 3, 2} and the layer of decoder is set as 2. "
                "The head number of multi-head attention is chosen from {8, 16}, and the dimension of multi-head "
                "attention’s output is set as 512.",
            ),
            (
                "What is the skip-length of Recurrent-skip layer for ETTh1, ETTh2, Weather and ECL dataset?", "24",
                "the skip-length of Recurrent-skip layer is set as 24 for the ETTh1, ETTh2, Weather and ECL dataset,",
                "sion of the Recurrent layer and Convolutional layer is chosen from {64, 128, 256} and {32, 64, 128} "
                "for Recurrent-skip layer, and the skip-length of Recurrent-skip layer is set as 24 for the ETTh1, "
                "ETTh2, Weather and ECL dataset, and set as 96 for the ETTm dataset.",
            ),
        ]
        for question, answer, quote, indexed in cases:
            with self.subTest(question=question):
                card = dict(question=question, answer=answer, page=13, chunk_number=1, supporting_excerpt=quote)
                chunks = [dict(self.chunks[0], page=13, chunk_number=1, text=indexed)]
                self.assertEqual(verified_flashcard_sources(card, chunks), [])
