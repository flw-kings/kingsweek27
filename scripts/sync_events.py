#!/usr/bin/env python3
"""Create and synchronise Hugo event bundles from the curated public CSV.

Python 3.12+.

The CSV owns structured metadata. Existing Markdown bodies and all other
bundle files are preserved. No files are deleted by this script.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

import yaml


ROOT = Path(__file__).resolve().parents[1]

CSV_FIELDS = (
    "id",
    "slug",
    "title",
    "short_title",
    "timetable_label",
    "start",
    "end",
    "venue",
    "categories",
    "summary",
    "description",
    "ticketed",
    "price",
    "ticket_url",
    "ticket_notes",
    "image",
    "image_alt",
    "status",
    "listed",
    "featured",
    "new",
)

REQUIRED_FIELDS = (
    "id",
    "slug",
    "title",
    "start",
    "ticketed",
    "status",
    "listed",
)

STATUSES = {"draft", "published", "cancelled"}
SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
WINDOWS_DRIVE_PATTERN = re.compile(r"^[A-Za-z]:")

MANAGED_COMMENT = (
    "# Managed by scripts/sync_events.py. Edit data/events.csv for metadata.\n"
    "# Front-matter edits are overwritten; the Markdown body is preserved.\n"
)

EMPTY_BODY_COMMENT = (
    "<!-- Add the public event description here. This comment is not visible. -->\n"
)


class SyncError(Exception):
    """A validation or synchronisation error that must stop the run."""


@dataclass(frozen=True)
class Event:
    values: dict[str, str]
    categories: tuple[str, ...]
    ticketed: bool
    listed: bool
    featured: bool
    new: bool

    @property
    def id(self) -> str:
        return self.values["id"]

    @property
    def slug(self) -> str:
        return self.values["slug"]

    def front_matter(self) -> dict[str, object]:
        """Return only approved public metadata, in a stable output order."""
        values = self.values

        # Native YAML timestamps are understood by Hugo as date/time values.
        # Quoted timestamps become strings, which are not reliably accepted
        # by dateFormat. CSV validation has already parsed these values.
        start = datetime.fromisoformat(values["start"])
        end = datetime.fromisoformat(values["end"]) if values["end"] else ""

        return {
            "id": self.id,
            "slug": self.slug,
            "title": values["title"],
            "short_title": values["short_title"],
            "timetable_label": values["timetable_label"],
            "start": start,
            "end": end,
            "venue": values["venue"],
            "categories": list(self.categories),
            "summary": values["summary"],
            "ticketed": self.ticketed,
            "price": values["price"],
            "ticket_url": values["ticket_url"],
            "ticket_notes": values["ticket_notes"],
            "image": values["image"],
            "image_alt": values["image_alt"],
            "status": values["status"],
            "listed": self.listed,
            "featured": self.featured,
            "new": self.new,
            "draft": values["status"] == "draft",
        }


@dataclass(frozen=True)
class ExistingPage:
    path: Path
    event_id: str
    slug: str
    raw: bytes
    body: bytes


@dataclass(frozen=True)
class PlannedFile:
    path: Path
    content: bytes
    action: str  # created, updated, or unchanged


@dataclass(frozen=True)
class Summary:
    created: int
    updated: int
    unchanged: int
    orphans: tuple[str, ...]

    @property
    def outdated(self) -> int:
        return self.created + self.updated


def _validate_row(
    values: dict[str, str],
    line: int,
    errors: list[str],
) -> Event | None:
    local_errors: list[str] = []

    def problem(message: str) -> None:
        local_errors.append(f"CSV line {line}: {message}")

    for field in REQUIRED_FIELDS:
        if not values[field].strip():
            problem(f"{field} is required")

    event_id = values["id"]
    if event_id != event_id.strip():
        problem("id must not have leading or trailing whitespace")
    if any(ord(character) < 32 for character in event_id):
        problem("id must not contain control characters")

    slug = values["slug"]
    if slug and not SLUG_PATTERN.fullmatch(slug):
        problem(
            "slug must contain only lowercase letters, numbers, and "
            "single hyphens between alphanumeric segments"
        )

    def parse_datetime(value: str, field: str) -> datetime | None:
        if not value:
            return None
        try:
            parsed = datetime.fromisoformat(value)
            offset = parsed.utcoffset()
        except (TypeError, ValueError):
            problem(f"{field} must be an ISO 8601 date/time with a timezone offset")
            return None

        if parsed.tzinfo is None or offset is None:
            problem(f"{field} must include a timezone offset")
        return parsed

    start_at = parse_datetime(values["start"], "start")
    end_at = parse_datetime(values["end"], "end")

    if start_at and end_at:
        try:
            if end_at <= start_at:
                problem("end must be later than start")
        except TypeError:
            problem("start and end must be comparable timezone-aware date/times")

    if values["status"] not in STATUSES:
        problem("status must be draft, published, or cancelled")

    def parse_boolean(field: str, *, blank_means_false: bool = False) -> bool:
        value = values[field]
        if blank_means_false and value == "":
            return False
        if value not in {"true", "false"}:
            problem(f"{field} must be exactly true or false")
            return False
        return value == "true"

    ticketed = parse_boolean("ticketed")
    listed = parse_boolean("listed")
    featured = parse_boolean("featured", blank_means_false=True)
    new_event = parse_boolean("new", blank_means_false=True)

    ticket_url = values["ticket_url"]
    if ticket_url:
        try:
            parsed_url = urlsplit(ticket_url)
            valid_url = (
                parsed_url.scheme in {"http", "https"}
                and bool(parsed_url.netloc)
                and not any(character.isspace() for character in ticket_url)
                and parsed_url.username is None
                and parsed_url.password is None
            )
        except ValueError:
            valid_url = False

        if not valid_url:
            problem("ticket_url must be a full HTTP/HTTPS URL without credentials")

    image = values["image"]
    if image:
        unsafe_image = (
            "\x00" in image
            or "\\" in image
            or image.startswith("/")
            or bool(WINDOWS_DRIVE_PATTERN.match(image))
            or any(part in {"", ".", ".."} for part in image.split("/"))
        )
        if unsafe_image:
            problem(
                "image must be a safe bundle-relative path without "
                "absolute paths, traversal, or backslashes"
            )

    if local_errors:
        errors.extend(local_errors)
        return None

    categories = tuple(
        part.strip() for part in values["categories"].split("|") if part.strip()
    )

    return Event(
        values=values,
        categories=categories,
        ticketed=ticketed,
        listed=listed,
        featured=featured,
        new=new_event,
    )


def read_events(csv_path: Path) -> list[Event]:
    """Read and validate the complete CSV without writing any content."""
    try:
        with csv_path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.reader(handle)
            try:
                header = next(reader)
            except StopIteration as exc:
                raise SyncError(f"{csv_path} is empty") from exc

            if tuple(header) != CSV_FIELDS:
                raise SyncError(
                    f"{csv_path} has an invalid schema.\n"
                    f"Expected: {','.join(CSV_FIELDS)}\n"
                    f"Found:    {','.join(header)}"
                )

            raw_rows = [(reader.line_num, row) for row in reader if row]
    except SyncError:
        raise
    except (OSError, UnicodeError, csv.Error) as exc:
        raise SyncError(f"Could not read {csv_path}: {exc}") from exc

    errors: list[str] = []
    events: list[Event] = []

    for line, row in raw_rows:
        if len(row) != len(CSV_FIELDS):
            errors.append(
                f"CSV line {line}: expected {len(CSV_FIELDS)} columns, found {len(row)}"
            )
            continue

        values = dict(zip(CSV_FIELDS, row, strict=True))
        event = _validate_row(values, line, errors)
        if event is not None:
            events.append(event)

    seen_ids: dict[str, int] = {}
    seen_slugs: dict[str, int] = {}

    for index, event in enumerate(events):
        line = raw_rows[index][0] if index < len(raw_rows) else "unknown"

        if event.id in seen_ids:
            errors.append(f"duplicate id: {event.id}")
        else:
            seen_ids[event.id] = index

        if event.slug in seen_slugs:
            errors.append(f"duplicate slug: {event.slug}")
        else:
            seen_slugs[event.slug] = index

    if errors:
        raise SyncError(
            "CSV validation failed; no content was changed:\n  - "
            + "\n  - ".join(errors)
        )

    return events


def _render_front_matter(event: Event) -> bytes:
    yaml_text = yaml.safe_dump(
        event.front_matter(),
        sort_keys=False,
        allow_unicode=True,
        default_flow_style=False,
        width=1000,
    )
    return ("---\n" + MANAGED_COMMENT + yaml_text + "---\n").encode("utf-8")


def _initial_body(event: Event) -> bytes:
    description = event.values["description"]
    if not description:
        return EMPTY_BODY_COMMENT.encode("utf-8")

    body = description.encode("utf-8")
    if not body.endswith(b"\n"):
        body += b"\n"
    return body


def _read_existing_page(path: Path) -> ExistingPage:
    """Split existing front matter and body without decoding or altering body."""
    raw = path.read_bytes()
    lines = raw.splitlines(keepends=True)

    if not lines or lines[0].rstrip(b"\r\n") != b"---":
        raise SyncError(f"{path} has no recognisable YAML front matter")

    closing_index = None
    for index, line in enumerate(lines[1:], start=1):
        if line.rstrip(b"\r\n") == b"---":
            closing_index = index
            break

    if closing_index is None:
        raise SyncError(f"{path} has unterminated YAML front matter")

    yaml_bytes = b"".join(lines[1:closing_index])
    body = b"".join(lines[closing_index + 1 :])

    try:
        metadata = yaml.safe_load(yaml_bytes.decode("utf-8"))
    except (UnicodeError, yaml.YAMLError) as exc:
        raise SyncError(
            f"Could not parse existing front matter in {path}: {exc}"
        ) from exc

    if not isinstance(metadata, dict):
        raise SyncError(f"{path} front matter must be a YAML mapping")

    event_id = metadata.get("id")
    slug = metadata.get("slug")

    if not isinstance(event_id, str) or not event_id:
        raise SyncError(f"{path} front matter has no usable string id")
    if not isinstance(slug, str) or not slug:
        raise SyncError(f"{path} front matter has no usable string slug")
    if slug != path.parent.name:
        raise SyncError(
            f"{path} front-matter slug {slug!r} does not match its directory"
        )

    return ExistingPage(
        path=path,
        event_id=event_id,
        slug=slug,
        raw=raw,
        body=body,
    )


def _existing_pages(content_root: Path) -> list[ExistingPage]:
    if not content_root.exists():
        return []

    return [
        _read_existing_page(path)
        for path in sorted(content_root.glob("*/index.md"))
        if path.is_file()
    ]


def _new_body_and_plan(
    events: list[Event],
    existing: list[ExistingPage],
    content_root: Path,
) -> tuple[list[PlannedFile], tuple[str, ...]]:
    by_path = {page.path: page for page in existing}
    by_id: dict[str, ExistingPage] = {}

    for page in existing:
        if page.event_id in by_id:
            raise SyncError(
                f"Multiple existing event pages contain id {page.event_id!r}"
            )
        by_id[page.event_id] = page

    conflicts: list[str] = []

    for event in events:
        destination = content_root / event.slug / "index.md"
        at_destination = by_path.get(destination)
        same_id = by_id.get(event.id)

        if same_id is not None and same_id.path != destination:
            conflicts.append(
                f"id {event.id!r} already belongs to {same_id.path}; "
                "an ID/slug change requires manual intervention"
            )

        if at_destination is not None and at_destination.event_id != event.id:
            conflicts.append(
                f"{destination} belongs to id {at_destination.event_id!r}, "
                f"not {event.id!r}; refusing to replace it"
            )

    if conflicts:
        raise SyncError(
            "Existing content conflicts with the CSV; no content was changed:\n  - "
            + "\n  - ".join(conflicts)
        )

    plans: list[PlannedFile] = []

    for event in events:
        destination = content_root / event.slug / "index.md"
        current = by_path.get(destination)
        front_matter = _render_front_matter(event)

        if current is None:
            plans.append(
                PlannedFile(
                    path=destination,
                    content=front_matter + _initial_body(event),
                    action="created",
                )
            )
            continue

        content = front_matter + current.body
        action = "unchanged" if content == current.raw else "updated"
        plans.append(PlannedFile(path=destination, content=content, action=action))

    csv_ids = {event.id for event in events}
    orphans = tuple(
        f"{page.slug} ({page.event_id})"
        for page in existing
        if page.event_id not in csv_ids
    )

    return plans, orphans


def synchronise(
    csv_path: Path,
    content_root: Path,
    *,
    check: bool = False,
) -> Summary:
    """Validate and plan everything before performing any writes."""
    events = read_events(csv_path)
    existing = _existing_pages(content_root)
    plans, orphans = _new_body_and_plan(events, existing, content_root)

    if not check:
        for plan in plans:
            if plan.action == "unchanged":
                continue
            plan.path.parent.mkdir(parents=True, exist_ok=True)
            plan.path.write_bytes(plan.content)

    return Summary(
        created=sum(plan.action == "created" for plan in plans),
        updated=sum(plan.action == "updated" for plan in plans),
        unchanged=sum(plan.action == "unchanged" for plan in plans),
        orphans=orphans,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="validate and report outdated files without writing anything",
    )
    parser.add_argument(
        "--csv",
        type=Path,
        default=ROOT / "data" / "events.csv",
        help=argparse.SUPPRESS,
    )
    parser.add_argument(
        "--content-root",
        type=Path,
        default=ROOT / "content" / "events",
        help=argparse.SUPPRESS,
    )
    args = parser.parse_args(argv)

    try:
        summary = synchronise(
            args.csv,
            args.content_root,
            check=args.check,
        )
    except SyncError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.check:
        print("Validation passed; planned changes (nothing was written):")

    print(f"Created:   {summary.created}")
    print(f"Updated:   {summary.updated}")
    print(f"Unchanged: {summary.unchanged}")
    print(f"Orphaned:  {len(summary.orphans)} (never deleted)")

    for orphan in summary.orphans:
        print(f"  - {orphan}")

    if args.check and summary.outdated:
        print(
            f"Check failed: {summary.outdated} event page(s) are missing or outdated.",
            file=sys.stderr,
        )
        return 1

    if args.check:
        print("Check passed: generated event pages are current.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
