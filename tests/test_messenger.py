import os
import time
import unittest
from datetime import datetime
from unittest.mock import patch

os.environ["SECRET_KEY"] = "test-secret"

import app as app_module


class MessengerRouteTests(unittest.TestCase):
    def setUp(self):
        app_module.app.config.update(TESTING=True)
        app_module._schema_checked["done"] = True
        app_module._last_reminder_check["ts"] = time.time()
        self.friend = self.make_friend(1, "Alice")
        self.other = self.make_friend(2, "Bob")
        self.outsider = self.make_friend(3, "Charlie")
        friends = [self.friend, self.other, self.outsider]
        self.patchers = [
            patch.object(app_module, "get_friend", side_effect=self.get_friend),
            patch.object(app_module, "get_friends", return_value=friends),
            patch.object(app_module, "get_visible_friend_ids", return_value={2}),
            patch.object(app_module, "get_unread_notification_count", return_value=0),
            patch.object(app_module, "get_setting", return_value="dmy"),
            patch.object(app_module, "_run_reminder_check"),
        ]
        for patcher in self.patchers:
            patcher.start()
        self.client = app_module.app.test_client()
        with self.client.session_transaction() as session:
            session["friend_id"] = 1
            session["csrf_token"] = "token"
        self.active = {
            "id": 7,
            "other_id": 2,
            "other_name": "Bob",
            "other_email": "bob@test.invalid",
            "other_status": "actief",
            "archived_at": None,
        }

    def tearDown(self):
        for patcher in reversed(self.patchers):
            patcher.stop()

    @staticmethod
    def make_friend(friend_id, name):
        return {
            "id": friend_id,
            "name": name,
            "email": f"{name.lower()}@test.invalid",
            "status": "actief",
            "must_change_password": 0,
            "password_hash": "hash",
            "is_admin": 0,
            "date_format": "dmy",
        }

    def get_friend(self, friend_id):
        return {
            1: self.friend,
            2: self.other,
            3: self.outsider,
        }.get(friend_id)

    def post(self, path, data=None):
        data = dict(data or {})
        data["csrf_token"] = "token"
        return self.client.post(path, data=data)

    def test_list_uses_circle_contacts_and_archive_filter(self):
        with patch.object(app_module, "get_conversations", return_value=[]) as conversations:
            response = self.client.get("/messages?archive=1&q=bob")

        self.assertEqual(response.status_code, 200)
        conversations.assert_called_once_with(1, True, "bob")
        html = response.get_data(as_text=True)
        self.assertIn('class="messenger', html)
        self.assertIn('<option value="2">', html)
        self.assertNotIn('<option value="3">', html)

    def test_new_message_requires_shared_circle(self):
        with patch.object(app_module, "send_message") as send:
            response = self.post(
                "/messages", {"recipient_id": "3", "body": "Hallo"}
            )

        self.assertEqual(response.status_code, 302)
        send.assert_not_called()

    def test_new_message_creates_conversation_and_notification_link(self):
        with (
            patch.object(
                app_module,
                "send_message",
                return_value={"id": 10, "conversation_id": 7},
            ) as send,
            patch.object(app_module, "_notify") as notify,
        ):
            response = self.post(
                "/messages", {"recipient_id": "2", "body": "Hallo"}
            )

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.location.endswith("/messages/7"))
        send.assert_called_once_with(1, 2, "Hallo")
        self.assertEqual(notify.call_args.args[0], 2)
        self.assertEqual(notify.call_args.args[3], "/messages/7")

    def test_conversation_view_marks_read_and_shows_history(self):
        message = {
            "id": 5,
            "conversation_id": 7,
            "sender_id": 2,
            "sender_name": "Bob",
            "body": "Een bericht in de historie",
            "created_at": datetime(2026, 1, 10, 12, 30),
            "is_read": 0,
            "reply_to_id": None,
            "quoted_text": None,
        }
        with (
            patch.object(app_module, "get_conversation", return_value=self.active),
            patch.object(app_module, "mark_conversation_read") as mark_read,
            patch.object(
                app_module,
                "get_conversation_messages",
                return_value={
                    "messages": [message],
                    "has_earlier": True,
                    "earlier_before_id": 5,
                },
            ),
            patch.object(app_module, "get_conversations", return_value=[]),
        ):
            response = self.client.get("/messages/7")

        self.assertEqual(response.status_code, 200)
        mark_read.assert_called_once_with(7, 1)
        html = response.get_data(as_text=True)
        self.assertIn("Een bericht in de historie", html)
        self.assertIn("Eerdere berichten laden", html)
        self.assertIn("Reageer", html)
        self.assertIn("Quote", html)

    def test_history_navigation_and_clickable_reply_quote(self):
        message = {
            "id": 5,
            "conversation_id": 7,
            "sender_id": 2,
            "sender_name": "Bob",
            "body": "Een reactie",
            "created_at": datetime(2026, 1, 10, 12, 30),
            "is_read": 0,
            "reply_to_id": 2,
            "reply_body": "Het oorspronkelijke bericht",
            "reply_sender_name": "Alice",
            "reply_deleted": 0,
            "quoted_text": None,
        }
        with (
            patch.object(app_module, "get_conversation", return_value=self.active),
            patch.object(app_module, "mark_conversation_read"),
            patch.object(
                app_module,
                "get_conversation_messages",
                return_value={
                    "messages": [message],
                    "has_earlier": False,
                    "earlier_before_id": None,
                },
            ) as history,
            patch.object(app_module, "get_conversations", return_value=[]),
        ):
            response = self.client.get("/messages/7?before=6")

        self.assertEqual(response.status_code, 200)
        history.assert_called_once_with(7, 1, before_id=6)
        html = response.get_data(as_text=True)
        self.assertIn("Nieuwste berichten", html)
        self.assertIn('id="message-5"', html)
        self.assertIn('class="message-quote reply-quote"', html)
        self.assertIn("before=3#message-2", html)

    def test_conversation_view_rejects_non_participant(self):
        with (
            patch.object(app_module, "get_conversation", return_value=None),
            patch.object(app_module, "mark_conversation_read") as mark_read,
        ):
            response = self.client.get("/messages/7")

        self.assertEqual(response.status_code, 404)
        mark_read.assert_not_called()

    def test_send_reply_and_quote(self):
        for field, value in (("reply_to_id", 4), ("quote_message_id", 4)):
            with self.subTest(field=field):
                with (
                    patch.object(
                        app_module, "get_conversation", return_value=self.active
                    ),
                    patch.object(
                        app_module,
                        "send_message",
                        return_value={"id": 10, "conversation_id": 7},
                    ) as send,
                    patch.object(app_module, "_notify"),
                ):
                    response = self.post(
                        "/messages/7/send", {"body": "Antwoord", field: value}
                    )

                self.assertEqual(response.status_code, 302)
                self.assertEqual(send.call_args.args[:3], (1, 2, "Antwoord"))
                self.assertEqual(send.call_args.kwargs[field], value)
                self.assertEqual(send.call_args.kwargs["conversation_id"], 7)

    def test_send_is_blocked_when_circle_is_no_longer_shared(self):
        active = dict(self.active, other_id=3, other_name="Charlie")
        with (
            patch.object(app_module, "get_conversation", return_value=active),
            patch.object(app_module, "send_message") as send,
        ):
            response = self.post("/messages/7/send", {"body": "Mag niet"})

        self.assertEqual(response.status_code, 302)
        send.assert_not_called()

    def test_archive_and_clear_actions(self):
        with (
            patch.object(app_module, "get_conversation", return_value=self.active),
            patch.object(
                app_module, "set_conversation_archived", return_value=True
            ) as archive,
        ):
            response = self.post("/messages/7/archive", {"archive": "1"})
        self.assertEqual(response.status_code, 302)
        archive.assert_called_once_with(7, 1, True)

        with (
            patch.object(app_module, "get_conversation", return_value=self.active),
            patch.object(app_module, "clear_conversation", return_value=True) as clear,
        ):
            response = self.post("/messages/7/clear")
        self.assertEqual(response.status_code, 302)
        clear.assert_called_once_with(7, 1)

    def test_delete_only_uses_visible_message_for_user(self):
        with (
            patch.object(
                app_module,
                "get_message_for_user",
                return_value={"id": 4, "conversation_id": 7},
            ),
            patch.object(app_module, "delete_message", return_value=True) as delete,
        ):
            response = self.post("/messages/4/delete")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.location.endswith("/messages/7"))
        delete.assert_called_once_with(4, 1)

        with (
            patch.object(app_module, "get_message_for_user", return_value=None),
            patch.object(app_module, "delete_message") as delete,
        ):
            response = self.post("/messages/4/delete")
        self.assertEqual(response.status_code, 404)
        delete.assert_not_called()

    def test_messenger_actions_require_csrf(self):
        response = self.client.post("/messages/7/send", data={"body": "Hallo"})
        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
