import json
import unittest
from unittest.mock import patch, MagicMock


class TestEvaluator(unittest.TestCase):

    @patch("backend.services.evaluator.client")
    def test_evaluate_returns_expected_keys(self, mock_client):
        mock_response = MagicMock()
        mock_response.content = [MagicMock()]
        mock_response.content[0].text = json.dumps({
            "overall_score": 72,
            "cefr_level": "B2",
            "confidence": "medium",
            "fluency_score": 70,
            "vocabulary_score": 75,
            "grammar_score": 68,
            "pronunciation_score": 74,
            "comprehension_score": 80,
            "strengths": [{"text": "Good fluency", "timestamp": "02:14"}],
            "concerns": [],
            "evidence": [{"timestamp": "02:14", "quote": "test", "dimension": "Fluency", "note": "Good"}],
            "candidate_speaking_time": 420,
            "word_count": 1200,
        })
        mock_client.messages.create.return_value = mock_response

        from backend.services.evaluator import evaluate
        import asyncio

        transcript = [
            {"role": "assistant", "text": "Hello", "timestamp": 0},
            {"role": "user", "text": "Hi there", "timestamp": 5},
        ]
        result = asyncio.get_event_loop().run_until_complete(evaluate(transcript))

        self.assertIn("overall_score", result)
        self.assertIn("cefr_level", result)
        self.assertIn("strengths", result)
        self.assertEqual(result["overall_score"], 72)
        self.assertEqual(result["cefr_level"], "B2")

    @patch("backend.services.evaluator.client")
    def test_evaluate_handles_api_error(self, mock_client):
        mock_client.messages.create.side_effect = Exception("API Error")

        from backend.services.evaluator import evaluate
        import asyncio

        transcript = [{"role": "user", "text": "Hello", "timestamp": 0}]
        result = asyncio.get_event_loop().run_until_complete(evaluate(transcript))

        self.assertIsNone(result["overall_score"])
        self.assertIn("error", result)

    @patch("backend.services.evaluator.client")
    def test_evaluate_inconclusive_flag(self, mock_client):
        mock_response = MagicMock()
        mock_response.content = [MagicMock()]
        mock_response.content[0].text = json.dumps({
            "overall_score": 30,
            "cefr_level": "A2",
            "confidence": "low",
            "fluency_score": 25,
            "vocabulary_score": 30,
            "grammar_score": 28,
            "pronunciation_score": 35,
            "comprehension_score": 40,
            "strengths": [],
            "concerns": [{"text": "Too short", "timestamp": "00:00"}],
            "evidence": [],
            "candidate_speaking_time": 120,
            "word_count": 200,
        })
        mock_client.messages.create.return_value = mock_response

        from backend.services.evaluator import evaluate
        import asyncio

        transcript = [{"role": "user", "text": "Hi", "timestamp": 0}]
        result = asyncio.get_event_loop().run_until_complete(evaluate(transcript, inconclusive=True))

        self.assertEqual(result["overall_score"], 30)
        mock_call_args = mock_client.messages.create.call_args
        prompt_content = mock_call_args.kwargs["messages"][0]["content"]
        self.assertIn("incomplete", prompt_content.lower())


if __name__ == "__main__":
    unittest.main()
