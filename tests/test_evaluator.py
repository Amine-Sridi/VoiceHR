import json
import unittest
from types import SimpleNamespace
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
        with patch("backend.services.evaluator.settings", SimpleNamespace(llm_provider="anthropic", anthropic_model="test")):
            result = asyncio.run(evaluate(transcript))

        self.assertIn("overall_score", result)
        self.assertIn("cefr_level", result)
        self.assertIn("strengths", result)
        # The application applies the requested weights, not the model's
        # legacy overall_score (70*.25 + 80*.25 + 68*.20 + 75*.15 + 74*.15).
        self.assertEqual(result["overall_score"], 73)
        self.assertEqual(result["cefr_level"], "B2")

    @patch("backend.services.evaluator.client")
    def test_evaluate_handles_api_error(self, mock_client):
        mock_client.messages.create.side_effect = Exception("API Error")

        from backend.services.evaluator import evaluate
        import asyncio

        transcript = [{"role": "user", "text": "Hello", "timestamp": 0}]
        with patch("backend.services.evaluator.settings", SimpleNamespace(llm_provider="anthropic", anthropic_model="test")):
            result = asyncio.run(evaluate(transcript))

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
        with patch("backend.services.evaluator.settings", SimpleNamespace(llm_provider="anthropic", anthropic_model="test")):
            result = asyncio.run(evaluate(transcript, inconclusive=True))

        self.assertEqual(result["overall_score"], 32)
        mock_call_args = mock_client.messages.create.call_args
        prompt_content = mock_call_args.kwargs["messages"][0]["content"]
        self.assertIn("incomplete", prompt_content.lower())

    def test_normalize_result_applies_requested_weights_and_metrics(self):
        from backend.services.evaluator import normalize_result

        transcript = [
            {"role": "user", "text": "I lead teams.", "timestamp": 5},
            {"role": "user", "text": "I solved the issue.", "timestamp": 20},
            {"role": "user", "text": "Remote work is effective.", "timestamp": 40},
        ]
        result = normalize_result({
            "overall_score": 1,
            "dimensions": {
                "interaction_comprehension": {"score": 80},
                "fluency_coherence": {"score": 60},
                "grammar_language_control": {"score": 70},
                "vocabulary_range": {"score": 50},
                "pronunciation_intelligibility": {"score": 90},
            },
            "evidence": [{"timestamp": "00:05", "quote": "I lead teams.", "dimension": "Fluency", "note": "Clear"}],
        }, transcript, duration_seconds=600)

        self.assertEqual(result["overall_score"], 70)
        self.assertEqual(result["cefr_level"], "B2")
        self.assertEqual(result["confidence"], "High")
        self.assertEqual(result["word_count"], 11)
        self.assertGreater(result["candidate_speaking_time"], 0)

    @patch("backend.services.evaluator.gemini_client")
    def test_evaluate_uses_gemini_structured_response(self, mock_gemini):
        from backend.services.evaluator import evaluate
        import asyncio

        response = MagicMock()
        response.text = json.dumps({
            "interaction_comprehension_score": 80,
            "fluency_coherence_score": 70,
            "grammar_language_control_score": 75,
            "vocabulary_range_score": 65,
            "pronunciation_intelligibility_score": 70,
            "evidence": [{"timestamp": "00:05", "quote": "I lead teams", "dimension": "Fluency", "note": "Clear"}],
        })
        mock_gemini.aio.models.generate_content.return_value = response
        transcript = [
            {"role": "user", "text": "I lead teams.", "timestamp": 5},
            {"role": "user", "text": "I solved the issue.", "timestamp": 20},
            {"role": "user", "text": "Remote work is effective.", "timestamp": 40},
        ]

        with patch("backend.services.evaluator.settings", SimpleNamespace(
            llm_provider="gemini", gemini_model="gemini-2.5-flash",
            gemini_evaluation_model="gemini-2.5-flash", gemini_api_key="test-key"
        )):
            result = asyncio.run(evaluate(transcript, duration_seconds=600))

        assert result["evaluation_status"] == "completed"
        assert result["overall_score"] == 73
        assert result["dimensions"]["interaction_comprehension"] == 80
        mock_gemini.aio.models.generate_content.assert_called_once()
        assert mock_gemini.aio.models.generate_content.call_args.kwargs["model"] == "gemini-2.5-flash"


if __name__ == "__main__":
    unittest.main()
