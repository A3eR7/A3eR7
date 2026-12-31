import io
import json
import os
import unittest
from contextlib import redirect_stdout
from email.message import Message
from email.utils import formatdate
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import call, patch
from urllib.error import HTTPError, URLError

from scripts import generate_profile, generate_repositories, generate_stats, github_api
from scripts.svg_assets import validate_svg, write_svg


def response(data):
    return io.BytesIO(json.dumps(data).encode())


def error(code, headers=None, message=b""):
    fields = Message()
    for key, value in (headers or {}).items():
        fields[key] = value
    return HTTPError("https://api.github.com/", code, "test", fields, io.BytesIO(message))


def repo(name, **changes):
    return dict({
        "name": name, "private": False, "visibility": "public", "archived": False,
        "stargazers_count": 1, "forks_count": 2,
    }, **changes)


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.open = self.enterContext(patch.object(github_api, "urlopen"))
        self.sleep = self.enterContext(patch.object(github_api.time, "sleep"))
        self.enterContext(patch.object(github_api.time, "time", return_value=1000))
        self.enterContext(patch.dict(os.environ, {"GITHUB_ACTIONS": "true", "GITHUB_TOKEN": "dummy"}))
        self.log = self.enterContext(redirect_stdout(io.StringIO()))
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.paths = [folder / "analytics.svg", folder / "repositories.svg"]
        self.enterContext(patch.object(generate_stats, "OUTPUT", self.paths[0]))
        self.enterContext(patch.object(generate_repositories, "OUTPUT", self.paths[1]))
        self.previous = '<svg xmlns="http://www.w3.org/2000/svg"><title>last</title></svg>'
        for path in self.paths:
            path.write_text(self.previous)

    def test_shared_authenticated_snapshot_and_filters(self):
        self.open.side_effect = [
            response({"public_repos": 3, "followers": 4}),
            response([repo("A3eR7"), repo("archived", archived=True), repo("hide", private=True),
                      repo("show", description="A & B <C>")]),
        ]
        generate_profile.main()
        self.assertEqual(self.open.call_count, 2)
        for args, kwargs in self.open.call_args_list:
            self.assertEqual(kwargs["timeout"], 15)
            self.assertEqual(args[0].get_header("Authorization"), "Bearer dummy")
            self.assertNotIn("Authorization", args[0].headers)  # not forwarded on redirect
        self.assertNotIn("dummy", self.log.getvalue())
        for path in self.paths:
            validate_svg(path)
        self.assertIn("STARS: 3", self.log.getvalue())
        self.assertIn("FORKS: 6", self.log.getvalue())
        self.assertIn("01 REPOSITORIES", self.paths[1].read_text())
        self.assertIn("A &amp; B &lt;C&gt;", self.paths[1].read_text())

    def test_missing_actions_token(self):
        os.environ.pop("GITHUB_TOKEN")
        with self.assertRaisesRegex(RuntimeError, "Missing GITHUB_TOKEN"):
            github_api.github_api("users/A3eR7")
        self.open.assert_not_called()

    def test_reset_and_retry_after(self):
        self.open.side_effect = [
            error(403, {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1010", "Retry-After": "5"}),
            error(429, {"Retry-After": formatdate(1015, usegmt=True)}),
            response({"ok": True}),
        ]
        self.assertTrue(github_api.github_api("test")["ok"])
        self.assertEqual(self.sleep.call_args_list, [call(11), call(15)])

    def test_secondary_limit(self):
        self.open.side_effect = [
            error(403, {"X-RateLimit-Remaining": "20", "X-RateLimit-Reset": "3600"},
                  b'{"message":"secondary rate limit"}'),
            response([]),
        ]
        self.assertEqual(github_api.github_api("test"), [])
        self.sleep.assert_called_once_with(60)

    def test_permissions_are_not_retried(self):
        for status in (401, 403, 404):
            with self.subTest(status=status):
                self.open.reset_mock()
                self.open.side_effect = error(status, {"X-RateLimit-Remaining": "45",
                                                       "X-RateLimit-Reset": "1010"})
                with self.assertRaisesRegex(RuntimeError, f"HTTP {status}"):
                    generate_profile.main()
                self.open.assert_called_once()
                self.sleep.assert_not_called()
                self.assert_unchanged()

    def test_timeout_and_server_recovery(self):
        self.open.side_effect = [TimeoutError(), error(503, {"Retry-After": "7"}), response([])]
        self.assertEqual(github_api.github_api("test"), [])
        self.assertEqual(self.sleep.call_args_list, [call(2), call(7)])

    def test_retry_limit_retains_last_valid_pair(self):
        self.open.side_effect = [error(500), URLError("unavailable"), error(502)]
        generate_profile.main()
        self.assertEqual(self.open.call_count, 3)
        self.assertEqual(self.sleep.call_args_list, [call(2), call(4)])
        self.assertIn("::warning::", self.log.getvalue())
        self.assert_unchanged()

    def test_long_wait_on_second_page_discards_partial_snapshot(self):
        self.open.side_effect = [
            response({"public_repos": 101, "followers": 1}),
            response([repo(str(i)) for i in range(100)]),
            error(429, {"Retry-After": "3600"}),
        ]
        generate_profile.main()
        self.assertTrue(self.open.call_args.args[0].full_url.endswith("page=2"))
        self.sleep.assert_not_called()
        self.assert_unchanged()

    def test_wait_budget_does_not_shorten_retry_after(self):
        self.open.side_effect = [error(429, {"Retry-After": "60"}), error(429, {"Retry-After": "40"})]
        generate_profile.main()
        self.assertEqual(self.open.call_count, 2)
        self.sleep.assert_called_once_with(60)
        self.assert_unchanged()

    def test_duplicate_repos_are_not_counted_twice(self):
        self.open.side_effect = [
            response({"public_repos": 2, "followers": 4}),
            response([repo("duplicate"), repo("duplicate")]),
        ]
        generate_profile.main()
        self.assertIn("::warning::", self.log.getvalue())
        self.assert_unchanged()

    def test_incomplete_response_and_invalid_fallback(self):
        self.open.side_effect = [response({"public_repos": 1, "followers": 1}), response([])]
        generate_profile.main()
        self.assert_unchanged()
        self.paths[1].write_text("<html/>")
        self.open.side_effect = error(403, {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "4800"})
        with self.assertRaises(ValueError):
            generate_profile.main()

    def test_invalid_svg_is_never_installed(self):
        with self.assertRaises(ValueError):
            write_svg(self.paths[0], "<html/>")
        self.assert_unchanged()

    def assert_unchanged(self):
        for path in self.paths:
            self.assertEqual(path.read_text(), self.previous)


if __name__ == "__main__":
    unittest.main()
