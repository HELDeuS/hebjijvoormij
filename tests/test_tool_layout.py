import os
import time
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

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

    def test_hide_own_is_preserved_without_a_hidden_form_field(self):
        with app_module.app.test_request_context(
            "/circles/9/tools?view=list&hide_own=1"
        ):
            context = app_module._tools_page_context(
                [make_tool(1)],
                "circle_tools",
                route_params={"circle_id": 9},
                query_params={"hide_own": "1"},
                toolbar_params={},
            )

        for url in (
            context["cards_url"],
            context["list_url"],
            context["list_base"],
            context["page_base"],
            context["clear_url"],
        ):
            self.assertEqual(query_params(url)["hide_own"], ["1"])
        self.assertNotIn("hide_own", context["toolbar_hidden"])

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


class LayoutNavigationTests(unittest.TestCase):
    def setUp(self):
        app_module.app.config.update(TESTING=True)
        app_module._schema_checked["done"] = True
        app_module._last_reminder_check["ts"] = time.time()
        self.friend = {
            "id": 1,
            "name": "Alice",
            "email": "alice@test.invalid",
            "phone": None,
            "status": "actief",
            "must_change_password": 0,
            "password_hash": "hash",
            "is_admin": 0,
            "date_format": "dmy",
        }
        self.circle_tools = [
            make_tool(1, name="Eigen boor"),
            make_tool(2, owner_id=2, owner_name="Bob", name="Boor van Bob"),
        ]
        self.patchers = [
            patch.object(app_module, "get_friend", return_value=self.friend),
            patch.object(app_module, "get_friends", return_value=[self.friend]),
            patch.object(app_module, "get_tools", return_value=self.circle_tools),
            patch.object(
                app_module,
                "get_circle",
                return_value={"id": 9, "name": "Buren"},
            ),
            patch.object(
                app_module,
                "get_circle_members",
                return_value=[{"friend_id": 1}, {"friend_id": 2}],
            ),
            patch.object(app_module, "get_unread_notification_count", return_value=0),
            patch.object(app_module, "get_setting", return_value="dmy"),
            patch.object(app_module, "get_distinct_values", return_value=[]),
            patch.object(app_module, "get_visible_tools", return_value=[]),
            patch.object(app_module, "get_friend_tools", return_value=[]),
            patch.object(app_module, "get_scoped_loans", return_value=[]),
            patch.object(app_module, "get_linked_tools_map", return_value={}),
            patch.object(app_module, "get_active_loan", return_value=None),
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

    def test_main_navigation_and_active_section(self):
        response = self.client.get("/tools")
        html = response.get_data(as_text=True)

        self.assertEqual(response.status_code, 200)
        self.assertIn('id="main-nav"', html)
        self.assertIn('id="nav-toggle"', html)
        for path, label in [
            ("/", "Overzicht"),
            ("/tools", "Gereedschap"),
            ("/loans", "Uitleningen"),
            ("/circles", "Kringen"),
            ("/messages", "Berichten"),
        ]:
            self.assertIn(f'href="{path}"', html)
            self.assertIn(label, html)
        self.assertIn(
            'href="/tools" class="active" aria-current="page"',
            html,
        )
        self.assertNotIn(">Beheer ▾</summary>", html)

        self.friend["is_admin"] = 1
        response = self.client.get("/friends")
        html = response.get_data(as_text=True)
        self.assertIn(">Beheer ▾</summary>", html)
        self.assertIn('class="active">Beheer', html)
        self.assertIn('href="/stats"', html)

    def test_profile_tabs_and_removed_mytools_route(self):
        response = self.client.get("/profile?tab=account")
        html = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        for tab, label in [
            ("tools", "Mijn gereedschap"),
            ("loans", "Mijn uitleningen"),
            ("account", "Account"),
        ]:
            self.assertIn(f'href="/profile?tab={tab}"', html)
            self.assertIn(label, html)
        self.assertIn(
            'href="/profile?tab=account" class="active" aria-current="page"',
            html,
        )
        self.assertIn("<h2>Mijn account</h2>", html)
        self.assertNotIn("<h2>Mijn gereedschap</h2>", html)

        response = self.client.get("/profile?tab=loans")
        self.assertIn("<h2>Mijn uitleningen</h2>", response.get_data(as_text=True))
        self.assertEqual(self.client.get("/mytools").status_code, 404)

    def test_circle_view_can_hide_and_show_own_tools(self):
        response = self.client.get("/circles/9/tools")
        html = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn("Eigen boor", html)
        self.assertIn("Boor van Bob", html)
        self.assertIn("Eigen gereedschap verbergen", html)

        response = self.client.get(
            "/circles/9/tools?hide_own=1&q=boor&category=Elektra"
            "&view=list&sort=brand&dir=desc"
        )
        html = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("Eigen boor", html)
        self.assertIn("Boor van Bob", html)
        self.assertIn("1 resultaat", html)
        self.assertIn('class="tool-list"', html)
        self.assertEqual(html.count('name="hide_own"'), 1)
        self.assertIn('name="hide_own" value="1" checked', html)
        self.assertIn("hide_own=1", html)

        response = self.client.get("/circles/9/tools")
        self.assertIn("Eigen boor", response.get_data(as_text=True))
        response = self.client.get("/tools")
        self.assertNotIn(
            "Eigen gereedschap verbergen",
            response.get_data(as_text=True),
        )

    def test_public_cards_have_details_and_profile_cards_have_manage(self):
        tool = make_tool(1)
        with patch.object(app_module, "get_visible_tools", return_value=[tool]):
            response = self.client.get("/tools")
        html = response.get_data(as_text=True)
        self.assertIn(">Details</a>", html)
        self.assertNotIn(">Beheer</a>", html)
        self.assertNotIn(" Goed te combineren met", html)

        with patch.object(app_module, "get_friend_tools", return_value=[tool]):
            response = self.client.get("/profile?tab=tools")
        html = response.get_data(as_text=True)
        self.assertIn(">Beheer</a>", html)
        self.assertNotIn(">Details</a>", html)

    def test_detail_contains_combi_management(self):
        tool = make_tool(1)
        other = make_tool(2, name="Schroefmachine")
        with (
            patch.object(app_module, "get_tool", return_value=tool),
            patch.object(
                app_module,
                "get_visible_tools",
                return_value=[tool, other],
            ),
        ):
            response = self.client.get("/tools/1")

        html = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn('class="inline link-add"', html)
        self.assertIn('action="/tools/1/link"', html)
        self.assertIn('<option value="2">Schroefmachine', html)
        self.assertIn('href="/tools/1/edit"', html)

    def test_management_actions_return_to_detail_or_profile(self):
        tool = make_tool(1)
        with (
            patch.object(app_module, "get_tool", return_value=tool),
            patch.object(app_module, "add_tool_link", return_value=True),
        ):
            response = self.client.post(
                "/tools/1/link",
                data={"linked_tool_id": "2", "csrf_token": "token"},
            )
        self.assertTrue(response.location.endswith("/tools/1"))

        with (
            patch.object(app_module, "get_tool", return_value=tool),
            patch.object(app_module, "update_tool", return_value=True),
        ):
            response = self.client.post(
                "/tools/1/edit",
                data={
                    "owner_id": "1",
                    "name": "Boormachine",
                    "csrf_token": "token",
                },
            )
        self.assertTrue(response.location.endswith("/tools/1"))

        with (
            patch.object(app_module, "get_tool", return_value=tool),
            patch.object(app_module, "remove_tool_image"),
        ):
            response = self.client.post(
                "/tools/1/image",
                data={"action": "remove", "csrf_token": "token"},
            )
        self.assertTrue(response.location.endswith("/tools/1"))

        with (
            patch.object(app_module, "get_tool", return_value=tool),
            patch.object(app_module, "delete_tool", return_value=True),
        ):
            response = self.client.post(
                "/tools/1/delete",
                data={"csrf_token": "token"},
            )
        self.assertTrue(response.location.endswith("/profile?tab=tools"))


class ToolRegistrationTests(unittest.TestCase):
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
        self.other = {
            "id": 2,
            "name": "Bob",
            "email": "bob@test.invalid",
            "status": "actief",
            "must_change_password": 0,
            "password_hash": "hash",
            "is_admin": 0,
            "date_format": "dmy",
        }
        self.patchers = [
            patch.object(app_module, "get_friend", side_effect=self.get_friend),
            patch.object(app_module, "suggest_tavily_image", return_value=None),
            patch.object(
                app_module,
                "tavily_image_search_configured",
                return_value=False,
            ),
            patch.object(
                app_module,
                "get_friends",
                return_value=[self.friend, self.other],
            ),
            patch.object(app_module, "get_unread_notification_count", return_value=0),
            patch.object(app_module, "get_setting", return_value="dmy"),
            patch.object(app_module, "get_distinct_values", return_value=[]),
            patch.object(app_module, "get_visible_tools", return_value=[]),
            patch.object(app_module, "get_friend_tools", return_value=[]),
            patch.object(app_module, "get_scoped_loans", return_value=[]),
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

    def get_friend(self, friend_id):
        return {1: self.friend, 2: self.other}.get(friend_id)

    def post_new(self, **overrides):
        data = {
            "owner_id": "1",
            "name": "Boormachine",
            "description": "Accuboormachine",
            "category": "Elektra",
            "brand": "Bosch",
            "model": "PSB",
            "csrf_token": "token",
        }
        data.update(overrides)
        return self.client.post("/profile/tools/new", data=data)

    def suggestion(self, query="Bosch PSB Boormachine"):
        return {
            "query": query,
            "image_url": "https://images.example.test/tool.jpg",
            "preview_url": "https://images.example.test/thumb.jpg",
            "title": "Bosch PSB",
            "creator": "Alice",
            "license": "CC0",
            "license_version": "1.0",
            "source": "flickr",
            "source_url": "https://example.test/photo/1",
            "license_note": "Openverse vermeldt de licentie.",
        }

    def test_registration_page_and_catalog_are_separate(self):
        response = self.client.get("/profile/tools/new")
        self.assertEqual(response.status_code, 200)
        self.assertIn('class="tool-form"', response.get_data(as_text=True))

        response = self.client.get("/tools")
        html = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn("Volledige catalogus", html)
        self.assertIn("tool-toolbar", html)
        self.assertNotIn("<h2>Gereedschap registreren</h2>", html)

        response = self.client.get("/profile?tab=tools")
        self.assertIn('href="/profile/tools/new"', response.get_data(as_text=True))

    def test_regular_user_cannot_choose_another_owner(self):
        with patch.object(app_module, "add_tool", return_value=42) as add_tool:
            response = self.post_new(owner_id="2")

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.location.endswith("/profile?tab=tools"))
        self.assertEqual(add_tool.call_args.args[0], 1)
        self.assertEqual(add_tool.call_args.args[1], "Boormachine")

    def test_admin_can_choose_active_owner(self):
        self.friend["is_admin"] = 1
        with patch.object(app_module, "add_tool", return_value=43) as add_tool:
            response = self.post_new(owner_id="2", name="Cirkelzaag")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(add_tool.call_args.args[0], 2)
        self.assertEqual(add_tool.call_args.args[1], "Cirkelzaag")

    def test_admin_rejects_inactive_owner(self):
        self.friend["is_admin"] = 1
        self.other["status"] = "nonactief"
        with patch.object(app_module, "add_tool") as add_tool:
            response = self.post_new(owner_id="2")

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.location.endswith("/profile/tools/new"))
        add_tool.assert_not_called()

    def test_validation_duplicate_and_csrf(self):
        with patch.object(app_module, "add_tool") as add_tool:
            response = self.post_new(name="")
            self.assertTrue(response.location.endswith("/profile/tools/new"))
            response = self.post_new(not_lendable="1", not_lendable_from="2026-02-30")
            self.assertTrue(response.location.endswith("/profile/tools/new"))
            add_tool.assert_not_called()

        with patch.object(app_module, "add_tool", return_value=None):
            response = self.post_new()
            self.assertTrue(response.location.endswith("/profile/tools/new"))
            with self.client.session_transaction() as session:
                self.assertIn(
                    ("error", "Dit gereedschap bestaat al."),
                    session["_flashes"],
                )

        with patch.object(app_module, "add_tool") as add_tool:
            response = self.client.post(
                "/profile/tools/new",
                data={"owner_id": "1", "name": "Boormachine"},
            )
            self.assertEqual(response.status_code, 400)
            add_tool.assert_not_called()

    def test_suggestion_requires_brand_model_and_csrf(self):
        with patch.object(app_module, "suggest_image") as suggest:
            response = self.post_new(action="suggest", brand="", model="")
            self.assertEqual(response.status_code, 200)
            self.assertIn(
                "Vul eerst merk en type in",
                response.get_data(as_text=True),
            )
            response = self.client.post(
                "/profile/tools/new",
                data={"action": "suggest", "brand": "Bosch", "model": "PSB"},
            )
            self.assertEqual(response.status_code, 400)
        suggest.assert_not_called()

    def test_suggestion_preserves_form_and_shows_acceptance_fields(self):
        with (
            patch.object(
                app_module,
                "suggest_image",
                return_value=self.suggestion(),
            ) as suggest,
            patch.object(app_module, "suggest_tavily_image") as tavily_search,
            patch.object(app_module, "add_tool") as add_tool,
        ):
            response = self.post_new(
                action="suggest",
                description="Behouden omschrijving",
            )

        self.assertEqual(response.status_code, 200)
        suggest.assert_called_once_with("Bosch PSB Boormachine")
        tavily_search.assert_not_called()
        add_tool.assert_not_called()
        html = response.get_data(as_text=True)
        self.assertIn('value="Bosch"', html)
        self.assertIn('value="PSB"', html)
        self.assertIn("Behouden omschrijving</textarea>", html)
        self.assertIn('src="https://images.example.test/thumb.jpg"', html)
        self.assertIn("CC0 1.0", html)
        self.assertIn("https://example.test/photo/1", html)
        self.assertIn('name="use_suggested_image" value="1"', html)
        self.assertIn('name="suggested_image_url"', html)
        self.assertIn('value="Bosch PSB Boormachine"', html)

    def test_no_suggestion_found_is_non_blocking(self):
        with patch.object(app_module, "suggest_image", return_value=None):
            response = self.post_new(action="suggest")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Openverse leverde geen bruikbaar plaatje", html)
        self.assertIn("Algemene webresultaten vereisen een Tavily API-sleutel", html)
        self.assertNotIn("tijdelijk niet beschikbaar", html)
        self.assertIn("Gereedschap registreren", html)

    def test_tavily_fallback_is_used_after_empty_openverse_result(self):
        web_suggestion = self.suggestion()
        web_suggestion.update(
            license="Rechten onbekend",
            license_version="",
            license_note="Externe webafbeelding; controleer de gebruiksrechten.",
        )
        with (
            patch.object(app_module, "suggest_image", return_value=None),
            patch.object(
                app_module,
                "suggest_tavily_image",
                return_value=web_suggestion,
            ) as tavily_search,
            patch.object(
                app_module,
                "tavily_image_search_configured",
                return_value=True,
            ),
        ):
            response = self.post_new(action="suggest")

        self.assertEqual(response.status_code, 200)
        tavily_search.assert_called_once_with("Bosch PSB Boormachine")
        html = response.get_data(as_text=True)
        self.assertIn("Rechten onbekend", html)
        self.assertIn("Externe webafbeelding; controleer de gebruiksrechten.", html)

    def test_configured_tavily_fallback_has_distinct_no_result_message(self):
        with (
            patch.object(app_module, "suggest_image", return_value=None),
            patch.object(
                app_module,
                "tavily_image_search_configured",
                return_value=True,
            ),
        ):
            response = self.post_new(action="suggest")

        self.assertEqual(response.status_code, 200)
        self.assertIn(
            "Openverse en Tavily leverden geen bruikbaar plaatje",
            response.get_data(as_text=True),
        )

    def test_accepted_suggestion_is_downloaded_after_registration(self):
        with (
            patch.object(app_module, "add_tool", return_value=42) as add_tool,
            patch.object(
                app_module,
                "download_image",
                return_value="tool_images/tool_42.jpg",
            ) as download,
            patch.object(app_module, "set_tool_image") as set_image,
        ):
            response = self.post_new(
                action="register",
                use_suggested_image="1",
                suggested_image_url="https://images.example.test/tool.jpg",
                suggested_query="Bosch PSB Boormachine",
            )

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.location.endswith("/profile?tab=tools"))
        add_tool.assert_called_once()
        download.assert_called_once_with("https://images.example.test/tool.jpg", 42)
        set_image.assert_called_once_with(42, "tool_images/tool_42.jpg")

    def test_changed_or_declined_suggestion_is_not_downloaded(self):
        for overrides in (
            {
                "use_suggested_image": "1",
                "suggested_image_url": "https://images.example.test/tool.jpg",
                "suggested_query": "Makita DTW Boormachine",
            },
            {
                "suggested_image_url": "https://images.example.test/tool.jpg",
                "suggested_query": "Bosch PSB Boormachine",
            },
        ):
            with self.subTest(overrides=overrides):
                with (
                    patch.object(app_module, "add_tool", return_value=42),
                    patch.object(app_module, "download_image") as download,
                    patch.object(app_module, "set_tool_image") as set_image,
                ):
                    response = self.post_new(action="register", **overrides)
                self.assertEqual(response.status_code, 302)
                download.assert_not_called()
                set_image.assert_not_called()

    def test_duplicate_tool_does_not_download_suggestion(self):
        with (
            patch.object(app_module, "add_tool", return_value=None),
            patch.object(app_module, "download_image") as download,
        ):
            response = self.post_new(
                action="register",
                use_suggested_image="1",
                suggested_image_url="https://images.example.test/tool.jpg",
                suggested_query="Bosch PSB Boormachine",
            )

        self.assertTrue(response.location.endswith("/profile/tools/new"))
        download.assert_not_called()

    def test_failed_suggestion_download_does_not_block_registration(self):
        with (
            patch.object(app_module, "add_tool", return_value=42),
            patch.object(app_module, "download_image", return_value=None),
            patch.object(app_module, "set_tool_image") as set_image,
        ):
            response = self.post_new(
                action="register",
                use_suggested_image="1",
                suggested_image_url="https://images.example.test/tool.jpg",
                suggested_query="Bosch PSB Boormachine",
            )

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.location.endswith("/profile?tab=tools"))
        set_image.assert_not_called()
        with self.client.session_transaction() as session:
            self.assertTrue(
                any(
                    category == "warning" and "kon niet worden opgeslagen" in message
                    for category, message in session["_flashes"]
                )
            )


if __name__ == "__main__":
    unittest.main()
