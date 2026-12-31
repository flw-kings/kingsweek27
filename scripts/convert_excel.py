#!/usr/bin/env python3
"""Convert the private King's Week Excel workbook into the public events CSV.

See EXCEL_WEBSITE_EXPORT.md for the workbook rules.

Only explicitly allowlisted columns are exported. Validation is completed
before data/events.csv is replaced. The candidate CSV is also checked using
the website's own sync_events.read_events() validator.

Python 3.12+.
"""

from __future__ import annotations

import argparse
import csv
import os
import re
import sys
import tempfile
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml
from openpyxl import load_workbook
from openpyxl.utils.datetime import from_excel

import sync_events


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "data" / "events.csv"
VENUES_PATH = ROOT / "data" / "hugo" / "venues.yaml"

LONDON = ZoneInfo("Europe/London")
PDF_START = time(8, 0)
PDF_END = time(23, 0)

# These columns must exist. Optional Website columns are handled separately.
REQUIRED_HEADERS = (
    "SUBJECT",
    "Day",
    "Category",
    "Location",
    "Wet weather venue",
    "START DATE",
    "END DATE",
    "Start time",
    "End time",
    "On website?",
    "Blurb text",
    "Ticketed?",
    "Price",
    "NEW?",
    "Website key",
)

CATEGORIES = (
    "Academic",
    "Arts and Crafts",
    "Charity",
    "Cultural",
    "Drama and Dance",
    "Food and Drink",
    "Inter-house Competition",
    "Music",
    "Pupils only",
    "Spoken Word",
    "Sport",
    "Tours and Exhibitions",
)

KEY_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
PRICE_PATTERN = re.compile(r"^£(\d+(?:\.\d{1,2})?)$")

WEEKDAY_NUMBERS = {
    "monday": 0,
    "mon": 0,
    "tuesday": 1,
    "tue": 1,
    "wednesday": 2,
    "wed": 2,
    "thursday": 3,
    "thu": 3,
    "friday": 4,
    "fri": 4,
    "saturday": 5,
    "sat": 5,
    "sunday": 6,
    "sun": 6,
}


class ConversionError(Exception):
    """An error that must leave the existing output CSV unchanged."""


class RowErrors(Exception):
    """Validation errors associated with one exported Excel row."""

    def __init__(self, messages: list[str]):
        super().__init__("\n".join(messages))
        self.messages = messages


@dataclass
class ConversionResult:
    events: list[dict[str, str]]
    omitted_rows: int
    fallback_labels: int
    warnings: list[str]
    sheet_name: str


def clean(value: object) -> str:
    """Return a trimmed string for an ordinary Excel value."""
    if value is None:
        return ""
    return str(value).strip()


def clean_multiline(value: object) -> str:
    """Return trimmed text with stable LF paragraph endings."""
    return (
        clean(value)
        .replace("\r\n", "\n")
        .replace("\r", "\n")
    )


def boolean_value(
    value: object,
    field: str,
    errors: list[str],
    *,
    default: bool | None,
    allow_short: bool = False,
) -> bool:
    """Parse a Yes/No cell, optionally permitting Y/N."""
    raw = clean(value)

    if not raw:
        if default is None:
            errors.append(f"{field} is required and must be Yes or No")
            return False
        return default

    normalised = raw.casefold()
    yes_values = {"yes", "y"} if allow_short else {"yes"}
    no_values = {"no", "n"} if allow_short else {"no"}

    if normalised in yes_values:
        return True
    if normalised in no_values:
        return False

    permitted = "Yes, No, Y, or N" if allow_short else "Yes or No"
    errors.append(f"{field} must be {permitted}; found {raw!r}")
    return False


def parse_excel_date(value: object, field: str, epoch: datetime) -> date:
    """Read an Excel date or one of the supported textual date formats."""
    if value is None or not clean(value):
        raise ValueError(f"{field} is required")

    if isinstance(value, datetime):
        return value.date()

    if isinstance(value, date):
        return value

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        try:
            converted = from_excel(value, epoch)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError(f"{field} is not a valid Excel date") from exc

        if isinstance(converted, datetime):
            return converted.date()
        if isinstance(converted, date):
            return converted

        raise ValueError(f"{field} does not contain a complete Excel date")

    raw = clean(value).replace("\u00a0", " ")

    try:
        return datetime.fromisoformat(raw).date()
    except ValueError:
        pass

    formats = (
        "%A, %d %B %Y",     # Thursday, 24 June 2027
        "%A %d %B %Y",
        "%d %B %Y",
        "%d %b %Y",
        "%Y-%m-%d",
        "%d/%m/%Y",
        "%d-%m-%Y",
    )

    for date_format in formats:
        try:
            return datetime.strptime(raw, date_format).date()
        except ValueError:
            continue

    raise ValueError(
        f"{field} must be an Excel date or a recognisable date; found {raw!r}"
    )


def time_from_seconds(seconds: float, field: str) -> time:
    rounded = int(round(seconds))

    if not 0 <= rounded < 24 * 60 * 60:
        raise ValueError(f"{field} must be a time within one day")

    hours, remainder = divmod(rounded, 60 * 60)
    minutes, seconds_remainder = divmod(remainder, 60)
    return time(hours, minutes, seconds_remainder)


def parse_excel_time(value: object, field: str) -> time:
    """Read an Excel time, day fraction, or HH:MM/HH:MM:SS text."""
    if value is None or not clean(value):
        raise ValueError(f"{field} is required")

    if isinstance(value, datetime):
        return value.time().replace(tzinfo=None)

    if isinstance(value, time):
        return value.replace(tzinfo=None)

    if isinstance(value, timedelta):
        return time_from_seconds(value.total_seconds(), field)

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if not 0 <= float(value) < 1:
            raise ValueError(
                f"{field} contains an invalid Excel time fraction: {value!r}"
            )
        return time_from_seconds(float(value) * 24 * 60 * 60, field)

    raw = clean(value)

    try:
        return time.fromisoformat(raw).replace(tzinfo=None)
    except ValueError:
        pass

    for time_format in ("%H:%M", "%H:%M:%S", "%I:%M %p", "%I:%M:%S %p"):
        try:
            return datetime.strptime(raw, time_format).time()
        except ValueError:
            continue

    raise ValueError(
        f"{field} must be an Excel time or HH:MM/HH:MM:SS; found {raw!r}"
    )


def format_money(amount: Decimal) -> str:
    if amount == 0:
        return "Free"
    if amount == amount.to_integral_value():
        return f"£{int(amount)}"
    return f"£{amount:.2f}"


def parse_price(value: object, errors: list[str]) -> str:
    """Return blank, Free, or a normalised pound amount."""
    if value is None or not clean(value):
        return ""

    amount: Decimal

    if isinstance(value, bool):
        errors.append("Price must not be a Boolean value")
        return ""

    if isinstance(value, (int, float, Decimal)):
        try:
            amount = Decimal(str(value))
        except InvalidOperation:
            errors.append(f"Price is not a valid number: {value!r}")
            return ""
    else:
        raw = clean(value)

        if raw.casefold() == "free":
            return "Free"

        match = PRICE_PATTERN.fullmatch(raw)
        if match is None:
            errors.append(
                "Price must be blank, Free, an Excel number, or an amount "
                f"such as £7.50; found {raw!r}"
            )
            return ""

        amount = Decimal(match.group(1))

    if not amount.is_finite() or amount < 0:
        errors.append(f"Price must be a non-negative amount; found {value!r}")
        return ""

    try:
        rounded = amount.quantize(Decimal("0.01"))
    except InvalidOperation:
        errors.append(f"Price is not a valid amount: {value!r}")
        return ""

    if amount != rounded:
        errors.append(f"Price cannot have more than two decimal places: {value!r}")
        return ""

    return format_money(amount)


def description_is_placeholder(description: str) -> bool:
    normalised = " ".join(description.split()).casefold()
    return (
        normalised in {"", "n/a", "na", "nn", "tbc", "tbd"}
        or not normalised.strip(".")
    )


def convert_event(
    record: dict[str, object],
    *,
    epoch: datetime,
    festival_start: date | None,
    festival_end: date | None,
) -> tuple[dict[str, str], bool, list[str]]:
    """Convert one row already marked On website? = Yes."""
    errors: list[str] = []
    warnings: list[str] = []

    subject = clean(record.get("SUBJECT"))
    key = clean(record.get("Website key"))

    if not key:
        errors.append("Website key is required")
    elif not KEY_PATTERN.fullmatch(key):
        errors.append(
            "Website key must contain lowercase letters, numbers, and single "
            "hyphens between alphanumeric segments"
        )

    title = clean(record.get("Website title")) or subject
    if not title:
        errors.append("SUBJECT or Website title is required")

    short_title = clean(record.get("Website short title")) or title

    supplied_label = clean(record.get("Website timetable label"))
    timetable_label = supplied_label or short_title
    used_fallback_label = not supplied_label

    summary = clean(record.get("Website summary"))

    description_override = clean_multiline(record.get("Website description"))
    description = (
        description_override
        or clean_multiline(record.get("Blurb text"))
    )

    if description_is_placeholder(description):
        errors.append(
            "A genuine public description is required in Website description "
            "or Blurb text"
        )

    category = clean(record.get("Category"))
    if category not in CATEGORIES:
        errors.append(
            f"Category must be one of: {', '.join(CATEGORIES)}; "
            f"found {category!r}"
        )

    location = clean(record.get("Location"))
    if not location:
        errors.append("Location is required")

    wet_weather_venue = clean(record.get("Wet weather venue"))
    if wet_weather_venue.casefold() == "nn":
        wet_weather_venue = ""

    status = clean(record.get("Website status")).casefold()
    if status in {"", "published"}:
        status = "published"
    elif status != "cancelled":
        errors.append(
            "Website status must be blank, published, or cancelled; "
            f"found {status!r}"
        )

    listed = boolean_value(
        record.get("Website listed?"),
        "Website listed?",
        errors,
        default=True,
    )
    featured = boolean_value(
        record.get("Website featured?"),
        "Website featured?",
        errors,
        default=False,
    )
    is_wet_weather = boolean_value(
        record.get("Use wet weather venue?"),
        "Use wet weather venue?",
        errors,
        default=False,
    )
    new_event = boolean_value(
        record.get("NEW?"),
        "NEW?",
        errors,
        default=False,
        allow_short=True,
    )
    ticketed = boolean_value(
        record.get("Ticketed?"),
        "Ticketed?",
        errors,
        default=None,
    )

    if is_wet_weather and not wet_weather_venue:
        errors.append(
            "Wet weather venue is required when Use wet weather venue? is Yes"
        )

    if featured and not listed:
        warnings.append(
            "Website featured? has no visible effect while Website listed? is No"
        )

    price = parse_price(record.get("Price"), errors)

    start_day: date | None = None
    end_day: date | None = None
    start_clock: time | None = None
    end_clock: time | None = None

    try:
        start_day = parse_excel_date(
            record.get("START DATE"), "START DATE", epoch
        )
    except ValueError as exc:
        errors.append(str(exc))

    try:
        end_day = parse_excel_date(
            record.get("END DATE"), "END DATE", epoch
        )
    except ValueError as exc:
        errors.append(str(exc))

    try:
        start_clock = parse_excel_time(record.get("Start time"), "Start time")
    except ValueError as exc:
        errors.append(str(exc))

    try:
        end_clock = parse_excel_time(record.get("End time"), "End time")
    except ValueError as exc:
        errors.append(str(exc))

    supplied_day = clean(record.get("Day")).casefold()
    if supplied_day and start_day is not None:
        if supplied_day not in WEEKDAY_NUMBERS:
            errors.append(f"Day is not a recognisable weekday: {supplied_day!r}")
        elif WEEKDAY_NUMBERS[supplied_day] != start_day.weekday():
            errors.append(
                f"Day says {clean(record.get('Day'))!r}, but START DATE is "
                f"{start_day:%A %Y-%m-%d}"
            )

    if festival_start and start_day and start_day < festival_start:
        errors.append(
            f"START DATE {start_day} is before festival start {festival_start}"
        )

    if festival_end and end_day and end_day > festival_end:
        errors.append(
            f"END DATE {end_day} is after festival end {festival_end}"
        )

    start_at: datetime | None = None
    end_at: datetime | None = None

    if start_day and start_clock:
        start_at = datetime.combine(start_day, start_clock).replace(
            tzinfo=LONDON
        )

    if end_day and end_clock:
        end_at = datetime.combine(end_day, end_clock).replace(tzinfo=LONDON)

    if start_day and end_day and start_day != end_day:
        errors.append(
            "START DATE and END DATE must be the same in version 1; "
            "overnight events are not supported"
        )

    if start_at and end_at:
        if end_at <= start_at:
            errors.append("End date/time must be later than start date/time")

        if start_at.time() < PDF_START or end_at.time() > PDF_END:
            errors.append(
                "Event must fit within the printable timetable's "
                "08:00–23:00 range"
            )

    if errors:
        raise RowErrors(errors)

    # All required date/time values have passed validation at this point.
    assert start_at is not None
    assert end_at is not None

    event = {
        "id": key,
        "slug": key,
        "title": title,
        "short_title": short_title,
        "timetable_label": timetable_label,
        "start": start_at.isoformat(timespec="seconds"),
        "end": end_at.isoformat(timespec="seconds"),
        # venue is always the usual venue. sync_events selects the effective
        # venue when is_wet_weather is true.
        "venue": location,
        "wet_weather_venue": wet_weather_venue,
        "is_wet_weather": str(is_wet_weather).lower(),
        "categories": category,
        "summary": summary,
        "description": description,
        "ticketed": str(ticketed).lower(),
        "price": price,
        "ticket_url": clean(record.get("Website ticket URL")),
        "ticket_notes": clean_multiline(record.get("Website ticket notes")),
        "image": clean(record.get("Website image")),
        "image_alt": clean(record.get("Website image alt")),
        "youtube_id": clean_multiline(record.get("Website YouTube IDs")),
        "status": status,
        "listed": str(listed).lower(),
        "featured": str(featured).lower(),
        "new": str(new_event).lower(),
    }

    return event, used_fallback_label, warnings


def row_context(row_number: int, record: dict[str, object]) -> str:
    subject = " ".join(clean(record.get("SUBJECT")).split())
    if len(subject) > 70:
        subject = subject[:67] + "..."
    suffix = f" ({subject})" if subject else ""
    return f"Excel row {row_number}{suffix}"


def read_workbook(
    workbook_path: Path,
    sheet_name: str | None,
    festival_start: date | None,
    festival_end: date | None,
) -> ConversionResult:
    if not workbook_path.is_file():
        raise ConversionError(f"Workbook does not exist: {workbook_path}")

    try:
        workbook = load_workbook(
            workbook_path,
            read_only=True,
            data_only=True,
        )
    except Exception as exc:
        raise ConversionError(
            f"Could not read {workbook_path}: {exc}\n"
            "Use an .xlsx/.xlsm workbook and ensure required formula cells "
            "have saved values."
        ) from exc

    warnings: list[str] = []
    errors: list[str] = []
    events: list[dict[str, str]] = []
    omitted_rows = 0
    fallback_labels = 0
    seen_keys: dict[str, int] = {}

    try:
        if sheet_name:
            if sheet_name not in workbook.sheetnames:
                raise ConversionError(
                    f"Worksheet {sheet_name!r} was not found. Available sheets: "
                    + ", ".join(workbook.sheetnames)
                )
            sheet = workbook[sheet_name]
        else:
            sheet = workbook.active
            if len(workbook.sheetnames) > 1:
                warnings.append(
                    f"No --sheet was supplied; using active worksheet "
                    f"{sheet.title!r}"
                )

        rows = sheet.iter_rows(values_only=True)
        header_values = next(rows, None)

        if header_values is None:
            raise ConversionError(f"Worksheet {sheet.title!r} is empty")

        headers = [clean(value) for value in header_values]
        header_index: dict[str, int] = {}
        duplicate_headers: set[str] = set()

        for index, header in enumerate(headers):
            if not header:
                continue
            if header in header_index:
                duplicate_headers.add(header)
            else:
                header_index[header] = index

        if duplicate_headers:
            raise ConversionError(
                "Duplicate worksheet headers: "
                + ", ".join(sorted(duplicate_headers))
            )

        missing_headers = [
            header for header in REQUIRED_HEADERS if header not in header_index
        ]
        if missing_headers:
            raise ConversionError(
                "Missing required worksheet headers: "
                + ", ".join(missing_headers)
            )

        epoch = workbook.epoch

        for row_number, values in enumerate(rows, start=2):
            if all(
                value is None
                or (isinstance(value, str) and not value.strip())
                for value in values
            ):
                continue

            # Keep one row in memory only. Non-allowlisted values never reach
            # the event dictionary or generated CSV.
            record = {
                header: values[index] if index < len(values) else None
                for header, index in header_index.items()
            }

            context = row_context(row_number, record)
            gate = clean(record.get("On website?"))
            normalised_gate = gate.casefold()

            if not normalised_gate or normalised_gate == "no":
                omitted_rows += 1
                continue

            if normalised_gate != "yes":
                errors.append(
                    f"{context}: On website? must be Yes or No; found {gate!r}"
                )
                continue

            try:
                event, used_fallback, row_warnings = convert_event(
                    record,
                    epoch=epoch,
                    festival_start=festival_start,
                    festival_end=festival_end,
                )
            except RowErrors as exc:
                errors.extend(f"{context}: {message}" for message in exc.messages)
                continue

            key = event["id"]
            if key in seen_keys:
                errors.append(
                    f"{context}: duplicate Website key {key!r}; "
                    f"first used on Excel row {seen_keys[key]}"
                )
                continue

            seen_keys[key] = row_number
            events.append(event)
            fallback_labels += int(used_fallback)
            warnings.extend(f"{context}: {warning}" for warning in row_warnings)

    finally:
        workbook.close()

    if errors:
        raise ConversionError(
            "Workbook validation failed; the output CSV was not changed:\n  - "
            + "\n  - ".join(errors)
        )

    if not events:
        raise ConversionError(
            "No valid events were marked On website? = Yes; "
            "the output CSV was not changed"
        )

    events.sort(
        key=lambda event: (
            datetime.fromisoformat(event["start"]),
            event["id"],
        )
    )

    return ConversionResult(
        events=events,
        omitted_rows=omitted_rows,
        fallback_labels=fallback_labels,
        warnings=warnings,
        sheet_name=sheet.title,
    )


def read_previous_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []

    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            return list(csv.DictReader(handle))
    except (OSError, UnicodeError, csv.Error) as exc:
        raise ConversionError(
            f"Could not read the previous CSV for comparison: {path}: {exc}"
        ) from exc


def new_venue_warnings(
    events: list[dict[str, str]],
    previous_rows: list[dict[str, str]],
) -> list[str]:
    """Warn about effective venues absent from venues.yaml and the old CSV."""
    known_venues: set[str] = set()

    if VENUES_PATH.exists():
        try:
            data = yaml.safe_load(VENUES_PATH.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, yaml.YAMLError) as exc:
            raise ConversionError(f"Could not inspect {VENUES_PATH}: {exc}") from exc

        if data is not None and not isinstance(data, dict):
            raise ConversionError(f"{VENUES_PATH} must contain a YAML mapping")

        if isinstance(data, dict):
            known_venues.update(str(name) for name in data)

    for row in previous_rows:
        for field in ("venue", "wet_weather_venue"):
            value = (row.get(field) or "").strip()
            if value:
                known_venues.add(value)

    if not known_venues:
        return []

    effective_venues = {
        (
            event["wet_weather_venue"]
            if event["is_wet_weather"] == "true"
            else event["venue"]
        )
        for event in events
    }

    return [
        f"Venue {venue!r} is not in venues.yaml or the previous CSV; "
        "review its public venue description"
        for venue in sorted(effective_venues)
        if venue and venue not in known_venues
    ]


def write_validated_csv(
    events: list[dict[str, str]],
    destination: Path,
    *,
    dry_run: bool,
) -> None:
    """Write a temporary CSV, validate it, then atomically replace output."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            prefix=".events-conversion-",
            suffix=".csv",
            dir=destination.parent,
            delete=False,
        ) as handle:
            temporary_path = Path(handle.name)

            writer = csv.DictWriter(
                handle,
                fieldnames=sync_events.CSV_FIELDS,
                lineterminator="\n",
                extrasaction="raise",
            )
            writer.writeheader()
            writer.writerows(events)

            handle.flush()
            os.fsync(handle.fileno())

        # Use
