import unittest
from unittest.mock import Mock

from event_timing import elapsed_minutes, timed_event_reply
from support import ChatSession, HelpCenter


class EventTimingTests(unittest.TestCase):
    def setUp(self):
        self.center = HelpCenter()
        self.passages = self.center.select("", "full")

    def test_elapsed_time_handles_number_words_and_ambiguity(self):
        self.assertEqual(elapsed_minutes("it has been half an hour"), 30)
        self.assertEqual(elapsed_minutes("two and a half days ago"), 3600)
        self.assertEqual(elapsed_minutes("twenty-five minutes ago"), 25)
        self.assertIsNone(elapsed_minutes("yesterday"))
        self.assertIsNone(elapsed_minutes("two hours ago, or 25 minutes ago"))

    def test_claim_window_uses_documented_limit_and_path(self):
        original = "I earned an event milestone but never collected it. Can I still claim it?"
        reply = timed_event_reply("The event ended 27 hours ago.", self.passages, original)
        self.assertIn("Events → Past Events", reply["message"])
        self.assertEqual(reply["sources"], ["E2"])
        expired = timed_event_reply("The event ended 51 hours ago.", self.passages, original)
        self.assertIn("expired", expired["message"])

    def test_delivery_wait_and_claim_window_are_separate(self):
        claimed = "I tapped Claim on my event milestone, but the Mailbox is empty."
        early = timed_event_reply(claimed + " It has been six minutes. What should I do?", self.passages, None)
        late = timed_event_reply(claimed + " It has been 21 minutes. What should I do?", self.passages, None)
        self.assertIn("reopen the game", early["message"])
        self.assertIn("Event Rewards", late["message"])
        scope = timed_event_reply(
            claimed + " Does the event claim window apply to delivery?", self.passages, None,
        )
        self.assertEqual(scope["sources"], ["E2", "E3"])
        self.assertIn("No.", scope["message"])

    def test_missing_facts_and_account_requests_go_to_model(self):
        for question in (
            "I tapped Claim on my event milestone and the Mailbox is empty.",
            "My event reward is still missing 20 minutes after I tapped Claim. Can you check the server?",
            "My group says the event claim window also applies to delivery. Is that true?",
            "My event reward is still missing 20 minutes after I tapped Claim. Is there a gem refund?",
        ):
            with self.subTest(question=question):
                self.assertIsNone(timed_event_reply(question, self.passages, None))

    def test_event_rule_requires_its_section_in_supplied_context(self):
        question = "I tapped Claim on my event milestone, but the Mailbox is empty 21 minutes later. What should I do?"
        self.assertIsNone(timed_event_reply(question, [self.center.passages["E2"]], None))

    def test_session_keeps_clarification_and_uses_its_followup(self):
        client = Mock()
        client.answer.return_value = {
            "response": {"status": "clarify", "message": "When did the event end?", "sources": ["E2"]},
            "issue": None,
        }
        session = ChatSession(self.center, client, "engineered", "full", event_timing=True)
        first = session.ask("The event is over. I earned the reward but never claimed it. Can I still claim it?")
        self.assertEqual(first["response"]["status"], "clarify")
        second = session.ask("It ended 26 hours ago.")
        self.assertEqual(second["source"], "event_timing")
        self.assertIn("Past Events", second["response"]["message"])
        client.answer.assert_called_once()


if __name__ == "__main__":
    unittest.main()
