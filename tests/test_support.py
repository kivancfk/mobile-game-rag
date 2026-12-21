from contextlib import redirect_stdout
from io import StringIO
import json
import unittest
from unittest.mock import Mock, patch

from support import (
    ChatSession, FALLBACK, HelpCenter, MODEL_OPTIONS, RETRY_TOKEN_LIMIT, ModelError, Ollama,
    messages_for, parse_reply, print_reply,
)


def response(status, message, sources=()):
    return {"status": status, "message": message, "sources": list(sources)}


class HelpCenterTests(unittest.TestCase):
    def setUp(self):
        self.center = HelpCenter()

    def test_lexical_context_skips_stop_words(self):
        self.assertEqual(self.center.retrieve("How is it?"), [])

    def test_full_context_includes_daily_rule_for_paraphrase(self):
        question = "What hour does the everyday gift refresh?"
        self.assertIn("D1", [p.id for p in self.center.select(question, "full")])
        self.assertEqual(len(self.center.select(question, "full")), 10)

    def test_reply_checks_citations_against_provided_passages(self):
        passages = [self.center.passages["E2"]]
        for sources in (["D1"], ["Z9"], []):
            with self.subTest(sources=sources):
                raw = json.dumps(response("answer", "A reply.", sources))
                self.assertIsNotNone(parse_reply(raw, passages)[1])
        raw = json.dumps(response("answer", "Use Past Events.", ["E2"]))
        self.assertIsNone(parse_reply(raw, passages)[1])

    def test_invalid_json_is_rejected(self):
        parsed, issue = parse_reply('{"status":', [])
        self.assertIsNone(parsed)
        self.assertIsNotNone(issue)


class ChatTests(unittest.TestCase):
    def setUp(self):
        self.center = HelpCenter()
        self.client = Mock()
        self.session = ChatSession(self.center, self.client, "engineered", "lexical")

    def test_followup_uses_prior_question_and_forwards_conversation(self):
        initial = "Can I claim my earned event milestone after the event ended?"
        second = "Yesterday."
        clarification = response("clarify", "When did it end?", ["E2"])
        self.client.answer.side_effect = [
            {"response": clarification, "issue": None},
            {"response": response("answer", "Use Past Events.", ["E2"]), "issue": None},
        ]
        self.session.ask(initial)
        self.assertEqual(self.center.retrieve(second), [])
        self.assertIn("E2", self.session.ask(second)["retrieved"])
        _, passages, variant, _ = self.client.answer.call_args.args
        history = list(self.session.history)[:-1]
        messages = messages_for(second, passages, variant, history)
        current = json.loads(messages[-1]["content"])
        self.assertEqual(current["conversation"], [{"player": initial, "support": "When did it end?"}])
        self.assertEqual(current["player_question"], f"{initial}\nLatest detail supplied by the player: {second}")
        self.session.reset()
        self.assertFalse(self.session.history)

    def test_invalid_model_reply_and_connection_error_have_same_fallback(self):
        for result in (
            {"response": response("answer", "Misleading text.", ["Z9"]), "issue": "Bad citation."},
            ModelError("Connection failed."),
        ):
            with self.subTest(result=result), redirect_stdout(StringIO()) as output:
                self.client.answer.side_effect = [result]
                self.assertEqual(print_reply(self.session, "Where is my reward?", True), 1)
                self.assertEqual(output.getvalue(), FALLBACK + "\n")
        self.assertTrue(all(reply is None for _, reply in self.session.history))


class OllamaTests(unittest.TestCase):
    def test_truncated_reply_gets_one_retry_with_higher_limit(self):
        first = {"issue": "Invalid JSON.", "finish_reason": "length", "latency_ms": 20}
        second = {"issue": "Still invalid JSON.", "finish_reason": "length", "latency_ms": 40}
        with patch.object(Ollama, "request", side_effect=[first, second]) as request:
            recorded = Ollama().answer("A question.", [], "baseline")
        self.assertEqual(request.call_count, 2)
        self.assertEqual(request.call_args_list[0].args[2]["num_predict"], MODEL_OPTIONS["num_predict"])
        self.assertEqual(request.call_args_list[1].args[2]["num_predict"], RETRY_TOKEN_LIMIT)
        self.assertEqual(recorded["first_attempt"], first)
        self.assertEqual(recorded["latency_ms"], 60)

    def test_invalid_citation_does_not_repeat_deterministic_request(self):
        failed = {"issue": "Bad citation.", "finish_reason": "stop"}
        with patch.object(Ollama, "request", return_value=failed) as request:
            self.assertEqual(Ollama().answer("A question.", [], "baseline"), failed)
        request.assert_called_once()


if __name__ == "__main__":
    unittest.main()
