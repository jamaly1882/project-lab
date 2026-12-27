# -*- coding: utf-8 -*-

from unittest import TestCase

from .desktop_webview import start_desktop_webview


class FakeWebView:
    def __init__(self):
        self.settings = {
            "OPEN_EXTERNAL_LINKS_IN_BROWSER": True,
            "ALLOW_DOWNLOADS": False,
        }
        self.start_calls = []

    def start(self, **kwargs):
        self.start_calls.append(kwargs)


class DesktopWebViewTests(TestCase):
    def test_frozen_windows_keeps_print_links_inside_native_webview(self):
        fake_webview = FakeWebView()

        start_desktop_webview(
            fake_webview,
            frozen=True,
            is_windows=True,
        )

        self.assertFalse(
            fake_webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"]
        )
        self.assertTrue(fake_webview.settings["ALLOW_DOWNLOADS"])
        self.assertEqual(
            fake_webview.start_calls,
            [{
                "debug": False,
                "private_mode": True,
                "gui": "edgechromium",
            }],
        )

    def test_development_does_not_force_windows_renderer(self):
        fake_webview = FakeWebView()

        start_desktop_webview(
            fake_webview,
            frozen=False,
            is_windows=True,
        )

        self.assertFalse(
            fake_webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"]
        )
        self.assertTrue(fake_webview.settings["ALLOW_DOWNLOADS"])
        self.assertEqual(
            fake_webview.start_calls,
            [{"debug": False, "private_mode": True}],
        )
