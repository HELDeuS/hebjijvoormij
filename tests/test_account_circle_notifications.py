import os
import time
import unittest
from unittest.mock import patch

os.environ["SECRET_KEY"] = "test-secret"

import app as app_module


class AccountCircleNotificationTests(unittest.TestCase):
    def setUp(self):
        app_module.app.config.update(TESTING=True)
        app_module._schema_checked["done"] = True
        app_module._last_reminder_check["ts"] = time.time()
        self.admin = self.make_friend(1, "Beheerder", "actief", is_admin=1)
        self.member = self.make_friend(2, "Lid", "in_behandeling")
        self.friends = {1: self.admin, 2: self.member}
        self.patchers = [
            patch.object(app_module, "get_friend", side_effect=self.get_friend),
            patch.object(
                app_module,
                "get_friends",
                return_value=[self.admin, self.member],
            ),
            patch.object(app_module, "get_unread_notification_count", return_value=0),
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

    @staticmethod
    def make_friend(friend_id, name, status, **overrides):
        friend = {
            "id": friend_id,
            "name": name,
            "email": f"{name.lower()}@test.invalid",
            "status": status,
            "must_change_password": 0,
            "password_hash": "hash",
            "is_admin": 0,
            "is_super_admin": 0,
            "date_format": "dmy",
        }
        friend.update(overrides)
        return friend

    def get_friend(self, friend_id):
        return self.friends.get(friend_id)

    def post(self, path, data=None):
        data = dict(data or {})
        data["csrf_token"] = "token"
        return self.client.post(path, data=data)

    def assert_activation_email(self, send_email):
        send_email.assert_called_once_with(
            "lid@test.invalid",
            "hebjijvoormij - Account geactiveerd",
            "Je account bij hebjijvoormij is geactiveerd. Je kunt nu inloggen.",
        )

    def assert_circle_notifications(self, send_message, send_email):
        message = "Je bent toegevoegd aan de kring 'Buurtklussers'."
        send_message.assert_called_once_with(1, 2, message)
        send_email.assert_called_once_with(
            "lid@test.invalid",
            "hebjijvoormij - Toegevoegd aan een kring",
            message,
        )

    def test_approving_registration_sends_email_only(self):
        with (
            patch.object(app_module, "approve_friend") as approve,
            patch.object(app_module, "send_email_async") as send_email,
            patch.object(app_module, "create_notification") as create_notification,
            patch.object(app_module, "send_message") as send_message,
        ):
            response = self.post("/friends/2/approve")

        self.assertEqual(response.status_code, 302)
        approve.assert_called_once_with(2)
        self.assert_activation_email(send_email)
        create_notification.assert_not_called()
        send_message.assert_not_called()

    def test_reactivating_account_sends_email_only(self):
        self.member["status"] = "nonactief"
        with (
            patch.object(app_module, "set_friend_status") as set_status,
            patch.object(app_module, "send_email_async") as send_email,
            patch.object(app_module, "create_notification") as create_notification,
            patch.object(app_module, "send_message") as send_message,
        ):
            response = self.post("/friends/2/status", {"action": "activate"})

        self.assertEqual(response.status_code, 302)
        set_status.assert_called_once_with(2, "actief")
        self.assert_activation_email(send_email)
        create_notification.assert_not_called()
        send_message.assert_not_called()

    def test_activating_an_active_account_does_not_send_another_email(self):
        self.member["status"] = "actief"
        with (
            patch.object(app_module, "set_friend_status"),
            patch.object(app_module, "send_email_async") as send_email,
        ):
            response = self.post("/friends/2/status", {"action": "activate"})

        self.assertEqual(response.status_code, 302)
        send_email.assert_not_called()

    def test_adding_circle_member_sends_messenger_message_and_email(self):
        self.member["status"] = "actief"
        circle = {"id": 9, "name": "Buurtklussers"}
        with (
            patch.object(app_module, "get_circle", return_value=circle),
            patch.object(app_module, "add_circle_member", return_value=True) as add,
            patch.object(app_module, "send_message") as send_message,
            patch.object(app_module, "send_email_async") as send_email,
            patch.object(app_module, "create_notification") as create_notification,
        ):
            response = self.post(
                "/circles/9/members",
                {"action": "add", "member_id": "2"},
            )

        self.assertEqual(response.status_code, 302)
        add.assert_called_once_with(9, 2)
        self.assert_circle_notifications(send_message, send_email)
        create_notification.assert_not_called()

    def test_adding_existing_circle_member_sends_no_notifications(self):
        circle = {"id": 9, "name": "Buurtklussers"}
        with (
            patch.object(app_module, "get_circle", return_value=circle),
            patch.object(app_module, "add_circle_member", return_value=False),
            patch.object(app_module, "send_message") as send_message,
            patch.object(app_module, "send_email_async") as send_email,
        ):
            response = self.post(
                "/circles/9/members",
                {"action": "add", "member_id": "2"},
            )

        self.assertEqual(response.status_code, 302)
        send_message.assert_not_called()
        send_email.assert_not_called()

    def test_assigning_another_circle_admin_sends_messenger_message_and_email(self):
        self.member["status"] = "actief"
        with (
            patch.object(app_module, "create_circle", return_value=9) as create,
            patch.object(app_module, "send_message") as send_message,
            patch.object(app_module, "send_email_async") as send_email,
            patch.object(app_module, "create_notification") as create_notification,
        ):
            response = self.post(
                "/circles",
                {"name": "Buurtklussers", "circle_admin_id": "2"},
            )

        self.assertEqual(response.status_code, 302)
        create.assert_called_once_with("Buurtklussers", 2)
        self.assert_circle_notifications(send_message, send_email)
        create_notification.assert_not_called()


if __name__ == "__main__":
    unittest.main()
