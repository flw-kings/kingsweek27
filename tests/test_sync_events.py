import csv
import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import sync_events  # noqa: E402


class SyncEventsTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.csv_path = self.root / "data" / "events.csv"
        self.content_root = self.root / "content" / "events"

    def tearDown(self):
        self.temporary_directory.cleanup()

    def row(self, **changes):
        row = {
            "id": "event-1",
            "slug": "event-one",
            "title": "Event One",
            "start": "2026-06-23T14:30:00+01:00",
            "end": "2026-06-23T15:30:00+01:00",
            "venue": "Festival Hall",
            "wet_weather_venue": "",
            "is_wet_weather": "false",
            "youtube_id": "",
            "new": "",
            "categories": "Music|Dance",
            "summary": "Initial summary",
            "description": "Initial description",
            "ticketed": "false",
            "price": "",
            "ticket_url": "",
            "ticket_notes": "",
            "image": "",
            "image_alt": "",
            "status": "published",
            "listed": "true",
            "featured": "",
        }
        row.update(changes)
        return row

    def write_csv(self, rows, fields=None):
        fields = fields or list(sync_events.CSV_FIELDS)
        self.csv_path.parent.mkdir(parents=True, exist_ok=True)

        with self.csv_path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)

    def sync(self, check=False):
        return sync_events.synchronise(
            self.csv_path,
            self.content_root,
            check=check,
        )

    def cli(self, *arguments):
        stdout = io.StringIO()
        stderr = io.StringIO()

        with redirect_stdout(stdout), redirect_stderr(stderr):
            result = sync_events.main(
                [
                    "--csv",
                    str(self.csv_path),
                    "--content-root",
                    str(self.content_root),
                    *arguments,
                ]
            )

        return result, stdout.getvalue(), stderr.getvalue()

    def metadata(self, path):
        text = path.read_text(encoding="utf-8")
        return yaml.safe_load(text.split("---", 2)[1])

    def test_creation_and_repeated_dates_are_independent(self):
        thursday = self.row(
            id="dance-thursday",
            slug="amazing-dance-thursday",
            title="Amazing Dance Performance (Thursday)",
            start="2026-06-25T19:30:00+01:00",
            end="2026-06-25T21:00:00+01:00",
            description="Thursday description",
        )
        friday = self.row(
            id="dance-friday",
            slug="amazing-dance-friday",
            title="Amazing Dance Performance (Friday)",
            start="2026-06-26T19:30:00+01:00",
            end="2026-06-26T21:00:00+01:00",
            description="Friday description",
        )

        self.write_csv([thursday, friday])

        result = self.sync()

        self.assertEqual(result.created, 2)
        thursday_path = self.content_root / "amazing-dance-thursday" / "index.md"
        friday_path = self.content_root / "amazing-dance-friday" / "index.md"

        thursday_metadata = self.metadata(thursday_path)
        friday_metadata = self.metadata(friday_path)

        self.assertEqual(thursday_metadata["id"], "dance-thursday")
        self.assertEqual(friday_metadata["id"], "dance-friday")
        self.assertNotEqual(
            thursday_metadata["start"],
            friday_metadata["start"],
        )
        self.assertTrue(
            thursday_path.read_text(encoding="utf-8").endswith("Thursday description\n")
        )
        self.assertTrue(
            friday_path.read_text(encoding="utf-8").endswith("Friday description\n")
        )

    def test_update_regenerates_body_and_preserves_other_bundle_files(self):
        row = self.row(description="Original description")
        self.write_csv([row])
        self.sync()

        destination = self.content_root / "event-one" / "index.md"
        destination.write_bytes(
            destination.read_bytes() + b"\nManual edit that must not survive.\n"
        )

        asset = destination.parent / "keep.txt"
        asset.write_text("keep me", encoding="utf-8")

        row["description"] = "First paragraph with _italics_.\r\n\r\nSecond paragraph."
        self.write_csv([row])
        result = self.sync()

        text = destination.read_text(encoding="utf-8")

        self.assertEqual(result.updated, 1)
        self.assertTrue(
            text.endswith("First paragraph with _italics_.\n\nSecond paragraph.\n")
        )
        self.assertNotIn("Manual edit", text)
        self.assertEqual(asset.read_text(encoding="utf-8"), "keep me")

    def test_check_idempotence_and_outdated_detection(self):
        row = self.row()
        self.write_csv([row])
        destination = self.content_root / "event-one" / "index.md"

        result, _, _ = self.cli("--check")
        self.assertEqual(result, 1)
        self.assertFalse(destination.exists())

        self.sync()
        generated = destination.read_bytes()

        second_run = self.sync()
        self.assertEqual(second_run.created, 0)
        self.assertEqual(second_run.updated, 0)
        self.assertEqual(second_run.unchanged, 1)
        self.assertEqual(destination.read_bytes(), generated)

        result, _, _ = self.cli("--check")
        self.assertEqual(result, 0)

        row["summary"] = "Changed summary"
        self.write_csv([row])
        before_check = destination.read_bytes()

        result, _, _ = self.cli("--check")
        self.assertEqual(result, 1)
        self.assertEqual(destination.read_bytes(), before_check)

    def test_unicode_commas_quotes_and_multiline_description(self):
        description = (
            'First line, with a comma.\n\nShe said "Hello".\n\n- Café\n- 日本語'
        )
        row = self.row(
            title="Café, “A quoted title”",
            summary="Déjà vu, with Unicode",
            description=description,
            price="£10",
        )
        self.write_csv([row])
        self.sync()

        destination = self.content_root / "event-one" / "index.md"
        text = destination.read_text(encoding="utf-8")

        self.assertEqual(self.metadata(destination)["title"], row["title"])
        self.assertEqual(self.metadata(destination)["price"], "£10")
        self.assertTrue(text.endswith(description + "\n"))

    def test_every_status_and_listed_combination(self):
        rows = []

        for status in ("draft", "published", "cancelled"):
            for listed in ("true", "false"):
                slug = f"{status}-{listed}"
                rows.append(
                    self.row(
                        id=slug,
                        slug=slug,
                        status=status,
                        listed=listed,
                        featured=(
                            "true"
                            if status == "cancelled" and listed == "false"
                            else ""
                        ),
                    )
                )

        self.write_csv(rows)
        self.sync()

        for row in rows:
            metadata = self.metadata(self.content_root / row["slug"] / "index.md")
            self.assertEqual(metadata["status"], row["status"])
            self.assertEqual(
                metadata["listed"],
                row["listed"] == "true",
            )
            self.assertEqual(
                metadata["draft"],
                row["status"] == "draft",
            )

        cancelled = self.metadata(self.content_root / "cancelled-false" / "index.md")
        draft = self.metadata(self.content_root / "draft-true" / "index.md")
        self.assertTrue(cancelled["featured"])
        self.assertFalse(cancelled["listed"])
        self.assertFalse(draft["featured"])

    def test_duplicate_ids_and_slugs_are_rejected(self):
        cases = [
            (
                "duplicate id",
                [
                    self.row(id="same-id", slug="first-slug"),
                    self.row(id="same-id", slug="second-slug"),
                ],
            ),
            (
                "duplicate slug",
                [
                    self.row(id="first-id", slug="same-slug"),
                    self.row(id="second-id", slug="same-slug"),
                ],
            ),
        ]

        for label, rows in cases:
            with self.subTest(label=label):
                self.write_csv(rows)
                with self.assertRaises(sync_events.SyncError):
                    self.sync()

    def test_invalid_values_are_rejected(self):
        cases = [
            ("numeric wet weather flag", {"is_wet_weather": "1"}),
            ("blank wet weather flag", {"is_wet_weather": ""}),
            (
                "enabled wet weather without alternate venue",
                {"is_wet_weather": "true", "wet_weather_venue": ""},
            ),
            ("invalid YouTube ID", {"youtube_id": "not a video"}),
            (
                "non-YouTube video URL",
                {"youtube_id": "https://example.org/watch?v=Y6mWu1aB7JY"},
            ),
            (
                "YouTube lookalike host",
                {"youtube_id": "https://youtube.com.example.org/watch?v=Y6mWu1aB7JY"},
            ),
            ("missing id", {"id": ""}),
            ("missing slug", {"slug": ""}),
            ("missing title", {"title": ""}),
            ("missing start", {"start": ""}),
            ("unsafe slug", {"slug": "../secret"}),
            ("uppercase slug", {"slug": "Not-Safe"}),
            ("traversal image", {"image": "../private.jpg"}),
            ("absolute image", {"image": "/tmp/private.jpg"}),
            ("backslash image", {"image": "..\\private.jpg"}),
            ("invalid start", {"start": "TBC"}),
            ("bare date", {"start": "2026-06-23"}),
            (
                "naive datetime",
                {"start": "2026-06-23T14:30:00"},
            ),
            (
                "end before start",
                {"end": "2026-06-23T13:30:00+01:00"},
            ),
            ("invalid status", {"status": "hidden"}),
            ("invalid ticketed", {"ticketed": "yes"}),
            ("invalid listed", {"listed": "True"}),
            ("invalid featured", {"featured": "1"}),
            (
                "invalid ticket URL",
                {"ticket_url": "javascript:alert(1)"},
            ),
        ]

        for label, changes in cases:
            with self.subTest(label=label):
                self.write_csv([self.row(**changes)])
                with self.assertRaises(sync_events.SyncError):
                    self.sync()

    def test_unexpected_columns_and_malformed_rows_are_rejected(self):
        row = self.row(internal_notes="must not be published")
        self.write_csv(
            [row],
            fields=[*sync_events.CSV_FIELDS, "internal_notes"],
        )

        with self.assertRaises(sync_events.SyncError):
            self.sync()

        self.csv_path.write_text(
            ",".join(sync_events.CSV_FIELDS) + "\nonly,two,columns\n",
            encoding="utf-8",
        )
        with self.assertRaises(sync_events.SyncError):
            self.sync()

    def test_invalid_csv_causes_no_partial_updates(self):
        original = self.row()
        self.write_csv([original])
        self.sync()

        destination = self.content_root / "event-one" / "index.md"
        before = destination.read_bytes()

        original["summary"] = "This valid update must not be applied"
        invalid_new_row = self.row(
            id="event-2",
            slug="event-two",
            start="not-a-date",
        )
        self.write_csv([original, invalid_new_row])

        with self.assertRaises(sync_events.SyncError):
            self.sync()

        self.assertEqual(destination.read_bytes(), before)
        self.assertFalse((self.content_root / "event-two" / "index.md").exists())

    def test_malformed_existing_front_matter_is_not_overwritten(self):
        destination = self.content_root / "event-one" / "index.md"
        destination.parent.mkdir(parents=True)
        malformed = b"---\nnot: [valid YAML\n---\nOriginal body\n"
        destination.write_bytes(malformed)
        self.write_csv([self.row()])

        with self.assertRaises(sync_events.SyncError):
            self.sync()

        self.assertEqual(destination.read_bytes(), malformed)

    def test_removed_csv_event_is_deleted(self):
        first = self.row()
        second = self.row(id="event-2", slug="event-two")
        self.write_csv([first, second])
        self.sync()

        removed_page = self.content_root / "event-two" / "index.md"
        retained_asset = removed_page.parent / "keep.txt"
        retained_asset.write_text("keep me", encoding="utf-8")

        self.write_csv([first])
        result = self.sync()

        self.assertEqual(result.deleted, 1)
        self.assertFalse(removed_page.exists())
        self.assertTrue(retained_asset.exists())

    def test_youtube_entries_are_normalised_in_order(self):
        row = self.row(
            youtube_id=(
                "Y6mWu1aB7JY\n\n"
                "https://youtu.be/dQw4w9WgXcQ\n"
                "https://www.youtube.com/watch?v=M7lc1UVf-VE&t=10\n"
                "https://www.youtube.com/embed/Y6mWu1aB7JY\n"
                "https://www.youtube.com/shorts/dQw4w9WgXcQ"
            )
        )
        self.write_csv([row])
        self.sync()

        metadata = self.metadata(self.content_root / "event-one" / "index.md")

        self.assertEqual(
            metadata["youtube_ids"],
            [
                "Y6mWu1aB7JY",
                "dQw4w9WgXcQ",
                "M7lc1UVf-VE",
                "Y6mWu1aB7JY",
                "dQw4w9WgXcQ",
            ],
        )

    def test_wet_weather_selects_effective_venue(self):
        row = self.row(
            venue="Festival Hall",
            wet_weather_venue="Festival Wet-Weather Hall",
            is_wet_weather="false",
        )
        self.write_csv([row])
        self.sync()

        destination = self.content_root / "event-one" / "index.md"
        metadata = self.metadata(destination)

        self.assertEqual(metadata["venue"], "Festival Hall")
        self.assertFalse(metadata["is_wet_weather"])

        row["is_wet_weather"] = "true"
        self.write_csv([row])
        self.sync()

        metadata = self.metadata(destination)
        self.assertEqual(metadata["venue"], "Festival Wet-Weather Hall")
        self.assertEqual(metadata["usual_venue"], "Festival Hall")
        self.assertTrue(metadata["is_wet_weather"])

    def test_excel_utf8_bom_is_accepted(self):
        self.write_csv([self.row()])
        self.csv_path.write_bytes(b"\xef\xbb\xbf" + self.csv_path.read_bytes())

        result = self.sync()
        self.assertEqual(result.created, 1)

    def test_id_and_slug_changes_require_manual_intervention(self):
        row = self.row()
        self.write_csv([row])
        self.sync()

        original_path = self.content_root / "event-one" / "index.md"
        before = original_path.read_bytes()

        changed_id = self.row(id="different-id")
        self.write_csv([changed_id])
        with self.assertRaises(sync_events.SyncError):
            self.sync()
        self.assertEqual(original_path.read_bytes(), before)

        changed_slug = self.row(slug="different-slug")
        self.write_csv([changed_slug])
        with self.assertRaises(sync_events.SyncError):
            self.sync()

        self.assertEqual(original_path.read_bytes(), before)
        self.assertFalse((self.content_root / "different-slug" / "index.md").exists())

    def test_title_change_does_not_change_identity_or_path(self):
        row = self.row()
        self.write_csv([row])
        self.sync()

        row["title"] = "A completely different display title"
        self.write_csv([row])
        self.sync()

        destination = self.content_root / "event-one" / "index.md"
        metadata = self.metadata(destination)

        self.assertEqual(metadata["id"], "event-1")
        self.assertEqual(metadata["slug"], "event-one")
        self.assertEqual(metadata["title"], row["title"])
        self.assertEqual(
            [path.name for path in self.content_root.iterdir()],
            ["event-one"],
        )


if __name__ == "__main__":
    unittest.main()
