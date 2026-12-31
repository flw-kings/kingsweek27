"""Build the Hugo site in a temporary directory and inspect its output.

These tests use a fixed public-safe CSV fixture. They never generate into or
modify the repository's real content directory.

Hugo is optional for a general local test run: these tests are skipped when it
is unavailable. Set HUGO_REQUIRED=1 to make a missing Hugo executable an error,
and optionally set HUGO_BIN to its path.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "hugo_site_events.csv"

sys.path.insert(0, str(ROOT / "scripts"))

import sync_events  # noqa: E402


LISTED_EVENTS = [
    "amazing-dance-thursday",
    "amazing-dance-friday",
    "stories-by-the-river",
    "printmaking-workshop",
    "open-air-music",
    "festival-history-talk",
    "cancelled-street-theatre",
]

FEATURED_EVENTS = [
    "amazing-dance-thursday",
    "open-air-music",
    "cancelled-street-theatre",
]


class EventCardParser(HTMLParser):
    """Collect event slugs from title links inside event-card articles."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.slugs = []
        self.in_card = False
        self.in_title_heading = False

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        classes = attributes.get("class", "").split()

        if tag == "article" and "event-card" in classes:
            self.in_card = True
            self.in_title_heading = False
            return

        if self.in_card and tag == "h3":
            self.in_title_heading = True
            return

        if self.in_card and self.in_title_heading and tag == "a":
            href = attributes.get("href", "")
            slug = href.rstrip("/").rsplit("/", 1)[-1]
            if slug:
                self.slugs.append(slug)

    def handle_endtag(self, tag):
        if tag == "h3":
            self.in_title_heading = False
        elif tag == "article" and self.in_card:
            self.in_card = False
            self.in_title_heading = False


class VisibleTextParser(HTMLParser):
    """Collect text without needing a third-party HTML parsing dependency."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def card_slugs(html):
    parser = EventCardParser()
    parser.feed(html)
    parser.close()
    return parser.slugs


def visible_text(html):
    parser = VisibleTextParser()
    parser.feed(html)
    parser.close()
    return " ".join(" ".join(parser.parts).split())


class HugoSiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        hugo_command = os.environ.get("HUGO_BIN", "hugo")
        cls.hugo = shutil.which(hugo_command)

        if cls.hugo is None:
            message = (
                "Hugo was not found. Install Hugo or set HUGO_BIN to its "
                "executable path."
            )
            if os.environ.get("HUGO_REQUIRED") == "1":
                raise RuntimeError(message)
            raise unittest.SkipTest(message)

        if not FIXTURE.is_file():
            raise AssertionError(f"Missing Hugo test fixture: {FIXTURE}")

        cls.temporary_directory = tempfile.TemporaryDirectory()

        try:
            temporary_root = Path(cls.temporary_directory.name)
            site_root = temporary_root / "site"
            cls.public = temporary_root / "public"
            site_root.mkdir()

            shutil.copy2(ROOT / "hugo.toml", site_root / "hugo.toml")
            shutil.copytree(ROOT / "themes", site_root / "themes")

            # Include optional site-level overrides and assets when present.
            for directory in ("layouts", "static"):
                source = ROOT / directory
                if source.exists():
                    shutil.copytree(source, site_root / directory)

            content_root = site_root / "content" / "events"

            # The source fixture is read-only; all generated files go into the
            # temporary site.
            sync_events.synchronise(FIXTURE, content_root)

            (content_root / "_index.md").write_text(
                "---\n"
                'title: "Events"\n'
                'description: "The complete festival timetable."\n'
                "---\n",
                encoding="utf-8",
            )

            command = [
                cls.hugo,
                "--source",
                str(site_root),
                "--destination",
                str(cls.public),
                "--environment",
                "production",
                "--gc",
            ]

            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=120,
                check=False,
            )

            if completed.returncode != 0:
                raise AssertionError(
                    "Hugo build failed.\n"
                    f"Command: {' '.join(command)}\n"
                    f"stdout:\n{completed.stdout}\n"
                    f"stderr:\n{completed.stderr}"
                )
        except Exception:
            cls.temporary_directory.cleanup()
            raise

    @classmethod
    def tearDownClass(cls):
        cls.temporary_directory.cleanup()

    def read_html(self, *parts):
        path = self.public.joinpath(*parts)
        self.assertTrue(path.is_file(), f"Expected generated file: {path}")
        return path.read_text(encoding="utf-8")

    def test_homepage_shows_only_featured_events(self):
        homepage = self.read_html("index.html")

        self.assertIn("<h2>Featured events</h2>", homepage)
        self.assertNotIn("<h2>All events</h2>", homepage)

        # Featured cards are now the only event cards on the homepage.
        self.assertEqual(card_slugs(homepage), FEATURED_EVENTS)

        homepage_text = visible_text(homepage)
        self.assertNotIn("Festival Film Screening", homepage_text)
        self.assertNotIn("Festival Exhibition", homepage_text)
        self.assertNotIn("Poetry Session", homepage_text)

    def test_timetable_is_complete_and_ordered_by_start(self):
        timetable = self.read_html("events", "index.html")

        self.assertEqual(card_slugs(timetable), LISTED_EVENTS)

        timetable_text = visible_text(timetable)
        self.assertNotIn("Festival Film Screening", timetable_text)
        self.assertNotIn("Festival Exhibition", timetable_text)
        self.assertNotIn("Poetry Session", timetable_text)

    def test_unlisted_direct_pages_exist_and_draft_does_not(self):
        film = self.read_html(
            "events",
            "festival-film-screening",
            "index.html",
        )
        self.assertIn("Festival Film Screening", visible_text(film))

        exhibition = self.read_html(
            "events",
            "cancelled-exhibition",
            "index.html",
        )
        exhibition_text = visible_text(exhibition)
        self.assertIn("Festival Exhibition", exhibition_text)
        self.assertIn("This event has been cancelled.", exhibition_text)

        draft_page = self.public / "events" / "draft-poetry-session" / "index.html"
        self.assertFalse(draft_page.exists())

    def test_category_listings_respect_listing_and_draft_status(self):
        dance = self.read_html("categories", "dance", "index.html")
        self.assertEqual(
            card_slugs(dance),
            [
                "amazing-dance-thursday",
                "amazing-dance-friday",
            ],
        )

        # Hugo may still generate a term page whose only event is unlisted.
        # Either an empty term page or no term page satisfies the listing rule.
        film_category = self.public / "categories" / "film" / "index.html"
        if film_category.exists():
            film_html = film_category.read_text(encoding="utf-8")
            self.assertEqual(card_slugs(film_html), [])
            self.assertNotIn(
                "Festival Film Screening",
                visible_text(film_html),
            )

        poetry_category = self.public / "categories" / "poetry" / "index.html"
        if poetry_category.exists():
            poetry_html = poetry_category.read_text(encoding="utf-8")
            self.assertNotIn("Poetry Session", visible_text(poetry_html))

    def test_cancellation_is_announced_with_text(self):
        timetable_text = visible_text(self.read_html("events", "index.html"))
        self.assertIn(
            "Cancelled: this event will not take place.",
            timetable_text,
        )

        single_text = visible_text(
            self.read_html(
                "events",
                "cancelled-street-theatre",
                "index.html",
            )
        )
        self.assertIn("This event has been cancelled.", single_text)

    def test_ticket_and_price_states(self):
        cases = {
            "amazing-dance-thursday": (
                [
                    "Tickets and pricing",
                    "Tickets required",
                    "Price: £10",
                    "Get tickets",
                ],
                ["No booking required."],
            ),
            "amazing-dance-friday": (
                [
                    "Tickets and pricing",
                    "No booking required.",
                    "Price: Free",
                ],
                ["Tickets required", "Get tickets"],
            ),
            "stories-by-the-river": (
                [
                    "Tickets and pricing",
                    "Tickets required",
                    "Price: Free",
                    "Get tickets",
                ],
                ["No booking required."],
            ),
            "printmaking-workshop": (
                [
                    "Tickets and pricing",
                    "Tickets required",
                    "Price: £8",
                ],
                ["No booking required.", "Get tickets"],
            ),
            "festival-history-talk": (
                [
                    "Tickets and pricing",
                    "Tickets required",
                    "Reserve a place at the venue box office.",
                ],
                [
                    "No booking required.",
                    "Get tickets",
                    "Price:",
                ],
            ),
            "open-air-music": (
                [],
                [
                    "Tickets and pricing",
                    "Tickets required",
                    "No booking required.",
                    "Price:",
                    "Get tickets",
                ],
            ),
        }

        for slug, (required, forbidden) in cases.items():
            with self.subTest(event=slug):
                html = self.read_html("events", slug, "index.html")
                text = visible_text(html)

                for expected in required:
                    self.assertIn(expected, text)

                for unexpected in forbidden:
                    self.assertNotIn(unexpected, text)

        ticket_links = {
            "amazing-dance-thursday": ("https://example.org/tickets/dance-thursday"),
            "stories-by-the-river": (
                "https://example.org/tickets/stories-by-the-river"
            ),
        }

        for slug, url in ticket_links.items():
            with self.subTest(event=slug, ticket_url=url):
                html = self.read_html("events", slug, "index.html")
                self.assertIn(f'href="{url}"', html)

    def test_missing_optional_fields_do_not_render_empty_labels(self):
        history_text = visible_text(
            self.read_html(
                "events",
                "festival-history-talk",
                "index.html",
            )
        )
        self.assertNotIn("Ends at", history_text)

        exhibition_text = visible_text(
            self.read_html(
                "events",
                "cancelled-exhibition",
                "index.html",
            )
        )
        self.assertNotIn("Venue:", exhibition_text)

    def test_description_videos_and_wet_weather_are_rendered(self):
        html = self.read_html(
            "events",
            "amazing-dance-thursday",
            "index.html",
        )
        text = visible_text(html)

        self.assertIn("<em>public-safe emphasis</em>", html)
        self.assertIn("A second paragraph for the Thursday performance.", text)

        self.assertEqual(html.count('class="event-video"'), 3)

        first = html.index("youtube-nocookie.com/embed/Y6mWu1aB7JY")
        second = html.index("youtube-nocookie.com/embed/dQw4w9WgXcQ")
        third = html.index("youtube-nocookie.com/embed/M7lc1UVf-VE")
        self.assertLess(first, second)
        self.assertLess(second, third)

        self.assertIn("Festival Wet-Weather Hall", text)
        self.assertIn("Wet weather venue", text)
        self.assertIn("Usually Festival Hall", text)


if __name__ == "__main__":
    unittest.main()
