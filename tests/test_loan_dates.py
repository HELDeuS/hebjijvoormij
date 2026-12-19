import os
import unittest
from unittest.mock import patch

os.environ["SECRET_KEY"] = "test-secret"

import app as app_module


class LoanPeriodParseTests(unittest.TestCase):
    def test_accepts_valid_period(self):
        result = app_module._parse_loan_period(
            {"date_from": "2026-01-10", "date_until": "2026-01-12"}
        )

        self.assertEqual(result, ("2026-01-10", "2026-01-12", None))

    def test_accepts_same_start_and_end_date(self):
        result = app_module._parse_loan_period(
            {"date_from": "2026-01-10", "date_until": "2026-01-10"}
        )

        self.assertEqual(result, ("2026-01-10", "2026-01-10", None))

    def test_rejects_missing_dates(self):
        for form in (
            {},
            {"date_from": "2026-01-10"},
            {"date_until": "2026-01-12"},
        ):
            with self.subTest(form=form):
                _, _, error = app_module._parse_loan_period(form)
                self.assertIsNotNone(error)

    def test_rejects_invalid_date_formats(self):
        for date_from, date_until in (
            ("2026-01-10", "2026/01/12"),
            ("not-a-date", "2026-01-12"),
            ("2026-02-30", "2026-03-01"),
        ):
            with self.subTest(date_from=date_from, date_until=date_until):
                _, _, error = app_module._parse_loan_period(
                    {"date_from": date_from, "date_until": date_until}
                )
                self.assertIsNotNone(error)

    def test_rejects_end_date_before_start_date(self):
        _, _, error = app_module._parse_loan_period(
            {"date_from": "2026-01-10", "date_until": "2026-01-09"}
        )

        self.assertEqual(error, "De tot-datum mag niet voor de vanaf-datum liggen.")


class LoanPeriodRouteTests(unittest.TestCase):
    def setUp(self):
        app_module.app.config.update(TESTING=True)
        app_module._schema_checked["done"] = True
        self.client = app_module.app.test_client()
        with self.client.session_transaction() as session:
            session["friend_id"] = 1
            session["csrf_token"] = "test-token"
        self.friend = {
            "id": 1,
            "name": "Lener",
            "status": "actief",
            "must_change_password": 0,
            "password_hash": "hash",
            "is_admin": 0,
        }
        self.tool = {
            "id": 2,
            "owner_id": 2,
            "name": "Boormachine",
            "not_lendable": 0,
        }

    def get_friend(self, friend_id):
        if friend_id == 1:
            return self.friend
        return {"id": 2, "name": "Eigenaar", "email": None}

    def post_period(self, date_from, date_until):
        with (
            patch.object(app_module, "get_friend", side_effect=self.get_friend),
            patch.object(app_module, "get_tool", return_value=self.tool),
            patch.object(app_module, "get_visible_tools", return_value=[self.tool]),
            patch.object(app_module, "create_loan_request", return_value=True) as create,
            patch.object(app_module, "_notify"),
            patch.object(app_module, "_run_reminder_check"),
        ):
            response = self.client.post(
                "/loans",
                data={
                    "action": "request",
                    "tool_id": "2",
                    "date_from": date_from,
                    "date_until": date_until,
                    "note": "",
                    "csrf_token": "test-token",
                },
            )
        return response, create

    def test_route_rejects_alternative_date_format_before_database(self):
        response, create = self.post_period("2026-01-10", "2026/01/09")

        self.assertEqual(response.status_code, 302)
        create.assert_not_called()

    def test_route_rejects_reversed_period_before_database(self):
        response, create = self.post_period("2026-01-10", "2026-01-09")

        self.assertEqual(response.status_code, 302)
        create.assert_not_called()

    def test_route_stores_valid_period(self):
        response, create = self.post_period("2026-01-10", "2026-01-12")

        self.assertEqual(response.status_code, 302)
        create.assert_called_once_with(2, 1, None, "2026-01-10", "2026-01-12")


if __name__ == "__main__":
    unittest.main()
