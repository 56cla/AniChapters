import unittest
from unittest.mock import patch
from anichapters.utils.desktop_services import Presence, ROOT, update_info


class DesktopTests(unittest.TestCase):
    def test_versions(self):
        for name in ("v6.1", "6.1.0", "6.0", "v.30", "v7-beta", "v6.0/other"):
            self.assertIsNone(update_info({"tag_name": name}, "6.1.0"))
        for flag in ("draft", "prerelease"):
            self.assertIsNone(update_info({"tag_name": "7.0", flag: True}, "6.1.0"))
        self.assertEqual(update_info({"tag_name": "v6.10"}, "6.9")[0], "v6.10")

    def test_preview(self):
        self.assertIsNotNone(update_info({"tag_name": "7.0.0"}, "7.0-beta.9"))
        self.assertIsNone(update_info({"tag_name": "6.1.0"}, "7.0-beta.9"))

    def test_download(self):
        asset = "AniChapters-Setup-6.2.0-x64.exe"
        url = f"{ROOT}/download/v6.2.0/{asset}"
        data = {
            "tag_name": "v6.2.0",
            "assets": [{"name": asset, "browser_download_url": url}],
        }
        self.assertEqual(
            update_info(data, "6.1.0", package="windows"), ("v6.2.0", f"{ROOT}/tag/v6.2.0", url)
        )
        data["assets"][0]["browser_download_url"] = "https://example.org/file"
        self.assertIsNone(update_info(data, "6.1.0", package="windows")[2])

    @patch("anichapters.utils.desktop_services.requests.post")
    @patch(
        "anichapters.utils.desktop_services.Path.read_text",
        return_value='{"project":"abcdefghijklmnopqrst","publishable":"sb_publishable_sample"}',
    )
    def test_session(self, read, post):
        instance = Presence()
        post.return_value.status_code = 404
        instance.run(instance.stop)
        self.assertEqual(
            post.call_args.kwargs["json"], {"session_token": instance.token}
        )
        self.assertNotEqual(instance.token, Presence().token)
        instance.enable(False)
        self.assertTrue(instance.stop.is_set())

    @patch("anichapters.utils.desktop_services.requests.post")
    @patch(
        "anichapters.utils.desktop_services.Path.read_text",
        return_value='{"project":"abcdefghijklmnopqrst","publishable":"sb_secret_example"}',
    )
    def test_secret_refused(self, read, post):
        instance = Presence()
        instance.run(instance.stop)
        post.assert_not_called()
