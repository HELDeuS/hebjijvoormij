import unittest
from unittest.mock import Mock, patch

import requests

import images


def make_result(**overrides):
    result = {
        "license": "cc0",
        "url": "https://images.example.test/tool.jpg",
        "thumbnail": "/v1/images/1/thumb/",
        "title": "Bosch PSB",
        "creator": "Alice",
        "license_version": "1.0",
        "source": "flickr",
        "foreign_landing_url": "https://example.test/photo/1",
    }
    result.update(overrides)
    return result


def make_tavily_result(**overrides):
    result = {
        "title": "Bosch PSM 100 A",
        "url": "https://www.bosch-diy.com/za/en/p/psm-100-a-06033b7000",
        "images": [
            {
                "url": "https://www.bosch-diy.com/image.png",
                "description": "PSM 100 A multi-sander",
            }
        ],
    }
    result.update(overrides)
    return result


class ImageSearchQueryTests(unittest.TestCase):
    def test_query_combines_brand_model_and_name(self):
        self.assertEqual(
            images.image_search_query(" Boormachine ", " Bosch ", " PSB "),
            "Bosch PSB Boormachine",
        )
        self.assertEqual(images.image_search_query(None, None, None), "")


class SuggestImageTests(unittest.TestCase):
    def test_returns_safe_cc0_result_with_relative_thumbnail(self):
        response = Mock()
        response.json.return_value = {"results": [make_result()]}
        with (
            patch.object(images.requests, "get", return_value=response) as get,
            patch.object(images, "_url_is_safe", return_value=True),
        ):
            suggestion = images.suggest_image("Bosch PSB Boormachine")

        self.assertEqual(suggestion["query"], "Bosch PSB Boormachine")
        self.assertEqual(suggestion["image_url"], "https://images.example.test/tool.jpg")
        self.assertEqual(
            suggestion["preview_url"],
            "https://api.openverse.org/v1/images/1/thumb/",
        )
        self.assertEqual(suggestion["title"], "Bosch PSB")
        self.assertEqual(suggestion["creator"], "Alice")
        self.assertEqual(suggestion["license"], "CC0")
        self.assertEqual(suggestion["source_url"], "https://example.test/photo/1")
        self.assertEqual(get.call_args.args[0], images.OPENVERSE_IMAGES_URL)
        self.assertEqual(
            get.call_args.kwargs["params"],
            {"q": "Bosch PSB Boormachine", "license": "cc0,pdm", "page_size": 5},
        )
        self.assertEqual(get.call_args.kwargs["timeout"], images.IMAGE_SEARCH_TIMEOUT)
        self.assertFalse(get.call_args.kwargs["allow_redirects"])
        response.raise_for_status.assert_called_once_with()

    def test_rejects_license_not_allowed_even_when_api_returns_it(self):
        response = Mock()
        response.json.return_value = {"results": [make_result(license="by")]}
        with (
            patch.object(images.requests, "get", return_value=response),
            patch.object(images, "_url_is_safe", return_value=True),
        ):
            self.assertIsNone(images.suggest_image("Bosch PSB"))

    def test_rejects_unsafe_urls_and_non_https_preview(self):
        response = Mock()
        response.json.return_value = {"results": [make_result()]}
        with (
            patch.object(images.requests, "get", return_value=response),
            patch.object(images, "_url_is_safe", return_value=False),
        ):
            self.assertIsNone(images.suggest_image("Bosch PSB"))

        response.json.return_value = {
            "results": [
                make_result(
                    url="http://images.example.test/tool.jpg",
                    thumbnail="http://images.example.test/thumb.jpg",
                )
            ]
        }
        with (
            patch.object(images.requests, "get", return_value=response),
            patch.object(images, "_url_is_safe", return_value=True),
        ):
            self.assertIsNone(images.suggest_image("Bosch PSB"))

    def test_blank_query_does_not_call_api(self):
        with patch.object(images.requests, "get") as get:
            self.assertIsNone(images.suggest_image("  "))
        get.assert_not_called()

    def test_empty_results_are_logged(self):
        response = Mock()
        response.json.return_value = {"results": []}
        with (
            patch.object(images.requests, "get", return_value=response),
            patch.object(images, "_log") as log,
        ):
            self.assertIsNone(images.suggest_image("Bosch PSM 100 A"))
        log.assert_called_once_with("plaatjes: Openverse gaf 0 resultaten")

    def test_request_and_json_errors_return_none(self):
        with patch.object(
            images.requests,
            "get",
            side_effect=requests.Timeout("timeout"),
        ):
            self.assertIsNone(images.suggest_image("Bosch PSB"))

        response = Mock()
        response.json.side_effect = ValueError("invalid json")
        with patch.object(images.requests, "get", return_value=response):
            self.assertIsNone(images.suggest_image("Bosch PSB"))


class TavilySuggestImageTests(unittest.TestCase):
    def test_missing_key_skips_request_and_is_logged(self):
        with (
            patch.dict(images.os.environ, {"TAVILY_API_KEY": ""}),
            patch.object(images.requests, "post") as post,
            patch.object(images, "_log") as log,
        ):
            self.assertIsNone(images.suggest_tavily_image("Bosch PSM 100 A"))
        post.assert_not_called()
        log.assert_called_once_with(
            "plaatjes: Tavily fallback overgeslagen (API-sleutel ontbreekt)"
        )

    def test_returns_image_with_source_and_unknown_rights(self):
        response = Mock()
        response.json.return_value = {"results": [make_tavily_result()]}
        with (
            patch.dict(images.os.environ, {"TAVILY_API_KEY": "test-key"}),
            patch.object(images.requests, "post", return_value=response) as post,
            patch.object(images, "_url_is_safe", return_value=True),
        ):
            suggestion = images.suggest_tavily_image("Bosch PSM 100 A")

        self.assertEqual(suggestion["image_url"], "https://www.bosch-diy.com/image.png")
        self.assertEqual(suggestion["preview_url"], "https://www.bosch-diy.com/image.png")
        self.assertEqual(suggestion["title"], "PSM 100 A multi-sander")
        self.assertEqual(suggestion["source"], "www.bosch-diy.com")
        self.assertEqual(
            suggestion["source_url"],
            "https://www.bosch-diy.com/za/en/p/psm-100-a-06033b7000",
        )
        self.assertEqual(suggestion["license"], "Rechten onbekend")
        self.assertIn("niet geverifieerd", suggestion["license_note"])
        self.assertEqual(post.call_args.args[0], images.TAVILY_SEARCH_URL)
        self.assertEqual(
            post.call_args.kwargs["json"],
            {
                "query": "Bosch PSM 100 A",
                "search_depth": "basic",
                "max_results": 5,
                "include_answer": False,
                "include_raw_content": False,
                "include_images": True,
                "include_image_descriptions": True,
                "safe_search": True,
            },
        )
        self.assertEqual(
            post.call_args.kwargs["headers"]["Authorization"],
            "Bearer test-key",
        )
        self.assertEqual(post.call_args.kwargs["timeout"], images.TAVILY_TIMEOUT)
        self.assertFalse(post.call_args.kwargs["allow_redirects"])

    def test_empty_results_are_logged(self):
        response = Mock()
        response.json.return_value = {"results": []}
        with (
            patch.dict(images.os.environ, {"TAVILY_API_KEY": "test-key"}),
            patch.object(images.requests, "post", return_value=response),
            patch.object(images, "_log") as log,
        ):
            self.assertIsNone(images.suggest_tavily_image("Bosch PSM 100 A"))
        log.assert_called_once_with("plaatjes: Tavily gaf 0 resultaten")

    def test_http_error_logs_status_without_api_key(self):
        response = Mock(status_code=429)
        response.raise_for_status.side_effect = requests.HTTPError(response=response)
        with (
            patch.dict(images.os.environ, {"TAVILY_API_KEY": "test-key"}),
            patch.object(images.requests, "post", return_value=response),
            patch.object(images, "_log") as log,
        ):
            self.assertIsNone(images.suggest_tavily_image("Bosch PSM 100 A"))
        log.assert_called_once_with("plaatjes: Tavily zoeken faalde (429)")
        self.assertNotIn("test-key", str(log.call_args))

    def test_rejects_missing_source_and_non_https_image(self):
        for result in (
            make_tavily_result(url=""),
            make_tavily_result(
                images=[{"url": "http://www.bosch-diy.com/image.png"}]
            ),
        ):
            with self.subTest(result=result):
                response = Mock()
                response.json.return_value = {"results": [result]}
                with (
                    patch.dict(images.os.environ, {"TAVILY_API_KEY": "test-key"}),
                    patch.object(images.requests, "post", return_value=response),
                    patch.object(images, "_url_is_safe", return_value=True),
                ):
                    self.assertIsNone(images.suggest_tavily_image("Bosch PSM 100 A"))


if __name__ == "__main__":
    unittest.main()
