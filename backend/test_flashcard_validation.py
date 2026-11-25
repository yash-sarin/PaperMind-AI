import unittest

from app.services.flashcard_validation_service import (
    is_usable_flashcard_candidate,
)


class FlashcardValidationTests(unittest.TestCase):
    def test_rejects_equation_from_corrupted_source_notation(self):
        candidate = {
            "question": "What equation defines M(qi, K)?",
            "answer": "M(qi, K) = ln PLK j=1 e qik? j / ? d",
            "page": 3,
            "chunk_number": 4,
        }
        source = [
            {
                "page": 3,
                "chunk_number": 4,
                "text": "M(qi, K) = ln LK X j=1 e qik? j ? d",
            }
        ]

        self.assertFalse(is_usable_flashcard_candidate(candidate, source))

    def test_rejects_saved_es_card_against_damaged_source_anchor(self):
        candidate = {
            "question": (
                "The function ES(Ai) = ΣLk j=1 exp(∆ai,j), "
                "where ∆ai,j = qikT j / √d."
            ),
            "answer": "ΣLk j=1 exp(∆ai,j)",
        }
        source = [
            {
                "page": 11,
                "chunk_number": 0,
                "text": (
                    "We define the function ES(Ai) = ?Lk j=1 "
                    "exp(?ai,j), where ?ai,j = qikT j / ?d."
                ),
            }
        ]

        self.assertFalse(is_usable_flashcard_candidate(candidate, source))

    def test_keeps_equation_when_source_notation_is_intact(self):
        candidate = {
            "question": "What equation defines M(qi, K)?",
            "answer": "M(qi, K) = ln sum(j=1..LK) exp(qi kj / sqrt(d))",
            "page": 3,
            "chunk_number": 4,
        }
        source = [
            {
                "page": 3,
                "chunk_number": 4,
                "text": (
                    "M(qi, K) = ln sum(j=1..LK) "
                    "exp(qi kj / sqrt(d)) - mean(qi kj / sqrt(d))"
                ),
            }
        ]

        self.assertTrue(is_usable_flashcard_candidate(candidate, source))

    def test_keeps_prose_card_even_if_same_source_has_damaged_math(self):
        candidate = {
            "question": "What does ProbSparse self-attention do?",
            "answer": (
                "It selects the top-u queries under M(qi, K) to reduce "
                "the dot-product work."
            ),
            "page": 3,
            "chunk_number": 4,
        }
        source = [
            {
                "page": 3,
                "chunk_number": 4,
                "text": "M(qi, K) = ln LK X j=1 e qik? j ? d",
            }
        ]

        self.assertTrue(is_usable_flashcard_candidate(candidate, source))

    def test_rejects_empty_and_malformed_candidates_safely(self):
        for candidate in (
            None,
            "not an object",
            {},
            {"question": "", "answer": "answer"},
            {"question": "question", "answer": None},
        ):
            with self.subTest(candidate=candidate):
                self.assertFalse(
                    is_usable_flashcard_candidate(candidate, [])
                )

    def test_damaged_equation_without_source_match_is_not_dropped(self):
        candidate = {
            "question": "What equation defines an unknown function?",
            "answer": "f(x) = ?",
            "page": 99,
            "chunk_number": 7,
        }

        self.assertTrue(is_usable_flashcard_candidate(candidate, []))

    def test_rejects_live_rendered_plk_equation_even_without_matching_coordinates(self):
        candidate = {
            "question": "What is the definition of M(qi, K)?",
            "answer": "M(qi, K) = ln PLK j=1 eqik⊤j / √d − LK PLK j=1 (qik⊤j / √d)",
        }
        self.assertFalse(is_usable_flashcard_candidate(candidate, []))


if __name__ == "__main__":
    unittest.main()
