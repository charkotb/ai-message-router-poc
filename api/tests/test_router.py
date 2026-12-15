import asyncio
import unittest
from unittest.mock import AsyncMock

from app.mailer import build_department_email
from app.models import DepartmentEmail, RouteMessageRequest


class TestMessageRouterCore(unittest.TestCase):
    def test_build_department_email_sets_reply_to_and_utf8(self) -> None:
        msg = build_department_email(
            sender_from="ai-router@example.com",
            recipient="kadry@example.com",
            reply_to="jan.nowak@example.com",
            subject="Wniosek urlopowy — Jan Nowak",
            body="Chciałbym zgłosić urlop na jutro.",
        )
        self.assertEqual(msg["From"], "ai-router@example.com")
        self.assertEqual(msg["To"], "kadry@example.com")
        self.assertEqual(msg["Reply-To"], "jan.nowak@example.com")
        self.assertEqual(msg["Subject"], "Wniosek urlopowy — Jan Nowak")
        self.assertIn("urlop", msg.get_content())

    def test_request_schema_validates_email_and_message(self) -> None:
        req = RouteMessageRequest(
            email="jan.nowak@example.com",
            message="Nie działa mi komputer",
        )
        self.assertEqual(str(req.email), "jan.nowak@example.com")
        self.assertEqual(req.message, "Nie działa mi komputer")

    def test_department_enum_contains_all_required_addresses(self) -> None:
        expected = {
            "human-resources@example.com",
            "help-desk@example.com",
            "it@example.com",
            "kadry@example.com",
            "other@example.com",
        }
        actual = {member.value for member in DepartmentEmail}
        self.assertEqual(actual, expected)


if __name__ == "__main__":
    unittest.main()
