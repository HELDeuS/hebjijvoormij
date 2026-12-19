import os
import time
import unittest
from urllib.parse import parse_qs, urlparse
from unittest.mock import patch

os.environ["SECRET_KEY"] = "test-secret"

import app as app_module


def make_tool(tool_id, **overrides):
    tool = {
        "id": tool_id,
        "owner_id": 1,
        "name": f"Boor {tool_id}",
        "description": "Accuboormachine",
        "category": "Elektra",
        "brand": "Bosch",
        "model": "PSB",
        "image_path": None,
        "not_lendable": 0,
        "not_lendable_reason": None,
        "not_lendable_from": None,
        "not_lendable_until": None,
        "owner_name": "Alice",
        "active_loan_id": None,
        "loan_id": None,
        "loan_status": None,
        "borrower_name": None,
        "date_from": None,
        "date_until": None,
    }
    tool.update(overrides)
    return tool


def query_params(url):
    return parse_qs(urlparse(url).query)


class ToolPageContextTests(unittest.TestCase):
    def test_urls_keep_filters_sort_and_page(self):
        tools = [make_tool(tool_id) for tool_id in range(1, 61)]
        with app_module.app.test_request_context(
            "/tools?view=list&q=boor&category=Elektra&sort=brand&dir=desc&page=2"
        ):
            context = app_module._tools_page_context(tools, "tools")
            self.assertEqual(app_module.session["tools_view"], "list")

        self.assertEqual(context["result_count"], 60)
        self.assertEqual(context["total_pages"], 2)
        self.assertEqual(context["page"], 2)
        self.assertEqual(len(context["tools_list"]), 10)
        self.assertEqual(context["list_action"], "/tools")

        cards = query_params(context["cards_url"])
        self.assertEqual(cards["view"], ["cards"])
        self.assertEqual(cards["q"], ["boor"])
        self.assertEqual(cards["category"], ["Elektra"])
        self.assertEqual(cards["sort"], ["brand"])
        self.assertEqual(cards["dir"], ["desc"])
        self.assertEqual(cards["page"], ["2"])

        list_base = query_params(context["list_base"])
        self.assertEqual(list_base["view"], ["list"])
        self.assertEqual(list_base["q"], ["boor"])
        self.assertEqual(list_base["category"], ["Elektra"])
        self.assertNotIn("sort", list_base)
        self.assertNotIn("dir", list_base)
        self.assertNotIn("page", list_base)

        page_base = query_params(context["page_base"])
        self.assertEqual(page_base["sort"], ["brand"])
        self.assertEqual(page_base["dir"], ["desc"])
        self.assertNotIn("page", page_base)

        clear = query_params(context["clear_url"])
        self.assertEqual(clear, {"view": ["list"]})
        self.assertEqual(
            context["toolbar_hidden"],
            {"view": "list", "sort": "brand", "dir": "desc"},
        )

    def test_circle_list_base_keeps_circle_path(self):
        with app_module.app.test_request_context("/circles/9/tools?view=list"):
            context = app_module._tools_page_context(
                [make_tool(1)],
                "circle_tools",
                route_params={"circle_id": 9},
            )

        self.assertEqual(urlparse(context["list_base"]).path, "/circles/9/tools")
        self.assertEqual(query_params(context["list_base"])["view"], ["list"])
        self.assertEqual(context["list_action"], "/circles/9/tools")

    def test_invalid_view_and_sort_fall_back(self):
        with app_module.app.test_request_context("/tools?view=other&sort=other&dir=other"):
            context = app_module._tools_page_context([make_tool(1)], "tools")

        self.assertEqual(context["view"], "cards")
        self.assertEqual(context["sort"], "name")
        self.assertEqual(context["direction"], "asc")


class ProfileToolListTests(unittest.TestCase):
    def setUp(self):
        app_module.app.config.update(TESTING=True)
        app_module._schema_checked["done"] = True
        app_module._last_reminder_check["ts"] = time.time()
        self.friend = {
            "id": 1,
            "name": "Alice",
            "email": "alice@test.invalid",
            "status": "actief",
            "must_change_password": 0,
            "password_hash": "hash",
            "is_admin": 0,
            "date_format": "dmy",
        }
        self.patchers = [
            patch.object(app_module, "get_friend", return_value=self.friend),
            patch.object(app_module, "get_friends", return_value=[self.friend]),
            patch.object(app_module, "get_unread_notification_count", return_value=0),
            patch.object(app_module, "get_setting", return_value="dmy"),
            patch.object(app_module, "get_scoped_loans", return_value=[]),
            patch.object(app_module, "get_distinct_values", return_value=[]),
            patch.object(app_module, "get_linked_tools_map", return_value={}),
            patch.object(app_module, "_run_reminder_check"),
        ]
        for patcher in self.patchers:
            patcher.start()
        self.client = app_module.app.test_client()
        with self.client.session_transaction() as session:
            session["friend_id"] = 1
            session["csrf_token"] = "token"

    def tearDown(self):
        for patcher in reversed(self.patchers):
            patcher.stop()

    def test_profile_list_shows_owner_and_active_loan(self):
        tool = make_tool(
            1,
            owner_name=None,
            active_loan_id=None,
            loan_id=8,
            loan_status="uitgeleend",
            borrower_name="Bob",
        )
        with patch.object(app_module, "get_friend_tools", return_value=[tool]):
            response = self.client.get("/profile?view=list")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn('class="tool-list"', html)
        self.assertIn("Alice", html)
        self.assertIn("Uitgeleend", html)
        self.assertIn("Boor 1", html)


if __name__ == "__main__":
    unittest.main()
