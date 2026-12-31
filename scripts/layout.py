#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
import tomllib
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime
from itertools import combinations
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
EPSILON = 1e-7

CATEGORY_COLOURS = {
    "music": "#59986E",
    "drama": "#C1A937",
    "dance": "#C1A937",
    "drama and dance": "#C1A937",
    "arts and crafts": "#7CDFCD",
    "sport": "#D86A4B",
    "sports": "#D86A4B",
    "academic": "#9AA49E",
    "pupils only": "#34586D",
    "inter-house competition": "#79292D",
    "inter house competition": "#79292D",
    "charity": "#724B7A",
    "cultural": "#34586D",
    "food and drink": "#CC7F96",
    "spoken word": "#79A9C6",
    "tours and exhibitions": "#427DA7",
}

DEFAULTS = {
    "orientation": "landscape",
    "day_start": "08:00",
    "day_end": "24:00",
    "min_event_width": 20.0,
    "lane_height": 12.0,
    "gap": 0.8,
    "auto_grow": True,
    "row_gap": 1.5,
    "debug": False,
}


class LayoutError(Exception):
    pass


@dataclass
class Event:
    id: str
    start: datetime
    end: datetime
    label: str
    venue: str
    category: str
    colour: str
    ink: str
    override: dict[str, Any] = field(default_factory=dict)

    left: float = 0.0
    width: float = 0.0
    lane: int = 0
    span: int = 1
    lanes: int = 1

    @property
    def day(self) -> date:
        return self.start.date()

    @property
    def start_minute(self) -> float:
        return self.start.hour * 60 + self.start.minute + self.start.second / 60

    @property
    def duration(self) -> float:
        return (self.end - self.start).total_seconds() / 60

    @property
    def end_minute(self) -> float:
        return self.start_minute + self.duration

    @property
    def right(self) -> float:
        return self.left + self.width


def normalise_category(value: str) -> str:
    value = value.strip().lower().replace("&", " and ")
    value = value.replace("—", "-").replace("–", "-")
    return " ".join(value.split())


def contrasting_ink(colour: str) -> str:
    value = colour.lstrip("#")
    red, green, blue = (int(value[index : index + 2], 16) for index in (0, 2, 4))
    brightness = 0.299 * red + 0.587 * green + 0.114 * blue
    return "#17242B" if brightness > 155 else "#FFFFFF"


def csv_bool(value: str | None) -> bool:
    return (value or "").strip().lower() in {"1", "true", "yes", "y"}


def read_events(path: Path, warnings: list[str]) -> list[Event]:
    events: list[Event] = []
    seen_ids: set[str] = set()

    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        for line_number, row in enumerate(csv.DictReader(handle), start=2):
            status = (row.get("status") or "").strip().lower()
            if status and status != "published":
                continue

            listed = (row.get("listed") or "").strip()
            if listed and not csv_bool(listed):
                continue

            event_id = (row.get("id") or "").strip()
            if not event_id:
                raise LayoutError(f"CSV line {line_number}: missing id")
            if event_id in seen_ids:
                raise LayoutError(f"Duplicate event id: {event_id}")
            seen_ids.add(event_id)

            raw_start = (row.get("start") or "").strip()
            raw_end = (row.get("end") or "").strip()

            if not raw_start or not raw_end:
                warnings.append(f"{event_id}: skipped because start/end is missing")
                continue

            try:
                start = datetime.fromisoformat(raw_start)
                end = datetime.fromisoformat(raw_end)
            except ValueError as error:
                raise LayoutError(
                    f"{event_id}: cannot parse start/end: {error}"
                ) from error

            if end <= start:
                raise LayoutError(f"{event_id}: end must be after start")
            if start.date() != end.date():
                raise LayoutError(
                    f"{event_id}: crosses midnight; overnight events "
                    "need splitting or separate ongoing-event handling"
                )

            category = (row.get("categories") or "").strip() or "Uncategorised"
            colour = CATEGORY_COLOURS.get(normalise_category(category))

            if colour is None:
                colour = "#747E83"
                warnings.append(
                    f"{event_id}: unknown category {category!r}; using grey"
                )

            label = (
                (row.get("timetable_label") or "").strip()
                or (row.get("short_title") or "").strip()
                or (row.get("title") or "").strip()
                or event_id
            )

            events.append(
                Event(
                    id=event_id,
                    start=start,
                    end=end,
                    label=label,
                    venue=effective_venue(row, event_id),
                    category=category,
                    colour=colour,
                    ink=contrasting_ink(colour),
                )
            )

    return events


def clock_minutes(value: str) -> int:
    try:
        hours, minutes = (int(part) for part in value.split(":"))
    except (ValueError, TypeError) as error:
        raise LayoutError(f"Invalid time {value!r}; expected HH:MM") from error

    if hours < 0 or not 0 <= minutes < 60:
        raise LayoutError(f"Invalid time {value!r}")
    return hours * 60 + minutes


def minute_label(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def horizontally_collides(
    first: Event,
    second: Event,
    gap: float,
) -> bool:
    return (
        first.left < second.right + gap - EPSILON
        and second.left < first.right + gap - EPSILON
    )


def assign_lanes(
    cluster: list[Event],
    gap: float,
    auto_grow: bool,
) -> None:
    lanes: list[list[Event]] = []

    def ensure_count(count: int) -> None:
        while len(lanes) < count:
            lanes.append([])

    def place(event: Event, lane: int) -> None:
        ensure_count(lane + event.span)
        event.lane = lane
        for index in range(lane, lane + event.span):
            lanes[index].append(event)

    pinned = sorted(
        (event for event in cluster if "lane" in event.override),
        key=lambda event: (event.left, event.id),
    )

    for event in pinned:
        lane = int(event.override["lane"]) - 1
        if lane < 0:
            raise LayoutError(f"{event.id}: lane numbers start at 1")

        ensure_count(lane + event.span)

        for index in range(lane, lane + event.span):
            for other in lanes[index]:
                if horizontally_collides(event, other, gap):
                    raise LayoutError(
                        f"Manual override conflict: {event.id} and "
                        f"{other.id} overlap in lane {index + 1}"
                    )

        place(event, lane)

    automatic = sorted(
        (event for event in cluster if "lane" not in event.override),
        key=lambda event: (
            event.left,
            event.start_minute,
            -event.duration,
            event.id,
        ),
    )

    for event in automatic:
        for candidate in range(len(lanes) + 1):
            blocked = False

            for index in range(
                candidate,
                min(candidate + event.span, len(lanes)),
            ):
                if any(
                    horizontally_collides(event, other, gap) for other in lanes[index]
                ):
                    blocked = True
                    break

            if not blocked:
                place(event, candidate)
                break
        else:
            raise AssertionError("A new lane should always be available")

    lane_count = len(lanes)
    for event in cluster:
        event.lanes = lane_count

    if not auto_grow:
        return

    # Grow vertically into free lanes, without creating a collision.
    for event in sorted(cluster, key=lambda item: (item.left, item.id)):
        if "span" in event.override:
            continue

        def candidate_is_free(candidate_lane: int) -> bool:
            for other in cluster:
                if other is event:
                    continue

                occupies_candidate = (
                    other.lane <= candidate_lane < other.lane + other.span
                )
                if occupies_candidate and horizontally_collides(event, other, gap):
                    return False
            return True

        if "lane" not in event.override:
            while event.lane > 0 and candidate_is_free(event.lane - 1):
                event.lane -= 1
                event.span += 1

        while event.lane + event.span < lane_count and candidate_is_free(
            event.lane + event.span
        ):
            event.span += 1

    for first, second in combinations(cluster, 2):
        share_lane_space = (
            first.lane < second.lane + second.span
            and second.lane < first.lane + first.span
        )
        if share_lane_space and horizontally_collides(first, second, 0):
            raise LayoutError(
                f"Internal layout collision between {first.id} and {second.id}"
            )


def page_metrics(settings: dict[str, Any]) -> dict[str, float | str]:
    orientation = str(settings["orientation"]).lower()

    if orientation != "landscape":
        raise LayoutError(
            'The single-sheet A3 timetable currently expects orientation = "landscape"'
        )

    # A3 landscape.
    paper_width, paper_height = 420.0, 297.0
    margin = 10.0
    day_gutter = 32.0

    content_width = paper_width - 2 * margin
    timeline_width = content_width - day_gutter

    # Heading, time axis, footer and surrounding vertical space.
    reserved_height = 34.0
    default_body_limit = paper_height - 2 * margin - reserved_height

    return {
        "orientation": orientation,
        "width": paper_width,
        "height": paper_height,
        "margin": margin,
        "content_width": content_width,
        "day_gutter": day_gutter,
        "timeline_width": timeline_width,
        "axis_height": 11.0,
        "body_limit": float(settings.get("max_body_height", default_body_limit)),
        "font_scale": 1.45,
    }


def layout_day(
    day: date,
    events: list[Event],
    settings: dict[str, Any],
    scale: float,
    timeline_width: float,
    warnings: list[str],
) -> dict[str, Any]:
    gap = float(settings["gap"])
    lane_height = float(settings["lane_height"])
    day_padding = 0.7

    for event in events:
        compact = bool(event.override.get("compact", False))
        minimum_width = float(
            event.override.get("min_width", settings["min_event_width"])
        )
        if compact and "min_width" not in event.override:
            minimum_width *= 0.8

        event.left = (event.start_minute - layout_day.day_start) * scale + float(
            event.override.get("nudge_x", 0)
        )
        event.width = max(
            event.duration * scale,
            minimum_width,
        )
        event.span = int(event.override.get("span", 1))

        if event.left < 0 or event.span < 1:
            raise LayoutError(f"{event.id}: invalid horizontal position or span")

        # Do not let a minimum-width box run off the right edge.
        if event.right > timeline_width:
            event.width = timeline_width - event.left
            warnings.append(f"{event.id}: minimum width clipped at the end of the day")

        if event.width < 2:
            raise LayoutError(f"{event.id}: insufficient horizontal space at day end")

    ordered = sorted(
        events,
        key=lambda event: (
            event.left,
            event.start_minute,
            -event.duration,
            event.id,
        ),
    )

    clusters: list[list[Event]] = []
    current: list[Event] = []
    current_edge = -math.inf

    for event in ordered:
        if current and event.left >= current_edge - EPSILON:
            clusters.append(current)
            current = []
            current_edge = -math.inf

        current.append(event)
        current_edge = max(current_edge, event.right + gap)

    if current:
        clusters.append(current)

    for cluster in clusters:
        assign_lanes(
            cluster,
            gap,
            bool(settings["auto_grow"]),
        )

    maximum_lanes = max(event.lanes for event in events)
    row_height = maximum_lanes * lane_height + 2 * day_padding

    return {
        "date": day.isoformat(),
        "weekday": f"{day:%a}".upper(),
        "date_label": f"{day.day} {day:%b}".upper(),
        "row_height": round(row_height, 3),
        "events": [
            {
                "id": event.id,
                "label": event.label,
                "venue": event.venue,
                "category": event.category,
                "start": event.start.strftime("%H:%M"),
                "left": round(event.left, 3),
                "width": round(event.width, 3),
                "top": round(
                    day_padding + event.lane * lane_height + 0.2,
                    3,
                ),
                "height": round(
                    event.span * lane_height - 0.6,
                    3,
                ),
                "colour": event.colour,
                "ink": event.ink,
                "compact": bool(event.override.get("compact", False)),
            }
            for event in sorted(
                events,
                key=lambda item: (item.left, item.lane, item.id),
            )
        ],
    }


# Set before calling layout_day; avoids passing the global start repeatedly.
layout_day.day_start = 0


def paginate(
    days: list[dict[str, Any]],
    body_limit: float,
    row_gap: float,
) -> list[dict[str, Any]]:
    groups: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    used = 0.0

    for day in days:
        height = day["row_height"]
        if height > body_limit + EPSILON:
            raise LayoutError(
                f"{day['date']}: requires {height:.1f}mm vertically, "
                f"but the page body limit is {body_limit:.1f}mm. "
                "Reduce min_event_width/lane_height or adjust overrides."
            )

        additional = height + (row_gap if current else 0)

        if current and used + additional > body_limit + EPSILON:
            groups.append(current)
            current = []
            used = 0.0
            additional = height

        current.append(day)
        used += additional

    if current:
        groups.append(current)

    pages = []
    for group in groups:
        offset = 0.0
        for day in group:
            day["offset"] = round(offset, 3)
            offset += day["row_height"] + row_gap

        pages.append(
            {
                "body_height": round(offset - row_gap, 3),
                "days": group,
            }
        )

    return pages


def derived_subtitle(days: list[date]) -> str:
    first, last = days[0], days[-1]
    if first == last:
        return f"{first.day} {first:%B %Y}"
    if first.year == last.year:
        return f"{first.day} {first:%B} – {last.day} {last:%B %Y}"
    return f"{first.day} {first:%B %Y} – {last.day} {last:%B %Y}"


def make_single_page(
    days: list[dict[str, Any]],
    body_limit: float,
    row_gap: float,
    warnings: list[str],
) -> list[dict[str, Any]]:
    """Put all days on one sheet, compacting vertically only if necessary."""
    gap_height = row_gap * max(0, len(days) - 1)
    available_for_days = body_limit - gap_height

    if available_for_days <= 0:
        raise LayoutError("No vertical space available for timetable days")

    original_height = sum(float(day["row_height"]) for day in days)

    # Never enlarge content merely to fill the sheet.
    scale = min(1.0, available_for_days / original_height)

    if scale < 0.70:
        warnings.append(
            f"Single A3 sheet requires substantial vertical compaction "
            f"({scale:.0%}); check the printed text size"
        )
    elif scale < 1.0:
        warnings.append(f"Single A3 sheet vertically compacted to {scale:.0%}")

    offset = 0.0

    for day in days:
        if scale < 1.0:
            day["row_height"] = round(day["row_height"] * scale, 3)

            for event in day["events"]:
                event["top"] = round(event["top"] * scale, 3)
                event["height"] = round(event["height"] * scale, 3)

        day["text_scale"] = round(scale, 3)
        day["offset"] = round(offset, 3)
        offset += day["row_height"] + row_gap

    body_height = offset - row_gap

    return [
        {
            "body_height": round(body_height, 3),
            "days": days,
        }
    ]


def effective_venue(row: dict[str, str], event_id: str) -> str:
    usual_venue = (row.get("venue") or "").strip()
    wet_weather_venue = (row.get("wet_weather_venue") or "").strip()
    flag = (row.get("is_wet_weather") or "").strip()

    if flag not in {"true", "false"}:
        raise LayoutError(f"{event_id}: is_wet_weather must be exactly true or false")

    if flag == "true":
        if not wet_weather_venue:
            raise LayoutError(
                f"{event_id}: wet_weather_venue is required when is_wet_weather is true"
            )
        return wet_weather_venue

    return usual_venue


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--events",
        type=Path,
        default=ROOT / "data/events.csv",
    )
    parser.add_argument(
        "--overrides",
        type=Path,
        default=ROOT / "data/layout.toml",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "build/layout.json",
    )
    args = parser.parse_args()

    warnings: list[str] = []

    try:
        config: dict[str, Any] = {}
        if args.overrides.exists():
            with args.overrides.open("rb") as handle:
                config = tomllib.load(handle)

        settings = {
            **DEFAULTS,
            **config.get("layout", {}),
        }
        document_settings = config.get("document", {})
        event_overrides = config.get("events", {})

        events = read_events(args.events, warnings)
        if not events:
            raise LayoutError("No published, listed, timed events found")

        known_ids = {event.id for event in events}
        for override_id in event_overrides:
            if override_id not in known_ids:
                warnings.append(
                    f"Override {override_id!r} does not match a laid-out event"
                )

        for event in events:
            event.override = event_overrides.get(event.id, {})

        metrics = page_metrics(settings)
        day_start = clock_minutes(settings["day_start"])
        day_end = clock_minutes(settings["day_end"])

        if day_end <= day_start:
            raise LayoutError("day_end must be after day_start")

        layout_day.day_start = day_start
        scale = float(metrics["timeline_width"]) / (day_end - day_start)

        for event in events:
            if event.start_minute < day_start or event.end_minute > day_end:
                raise LayoutError(
                    f"{event.id}: lies outside the shared time range "
                    f"{settings['day_start']}–{settings['day_end']}"
                )

        grouped: dict[date, list[Event]] = {}
        for event in events:
            grouped.setdefault(event.day, []).append(event)

        dates = sorted(grouped)
        years = {day.year for day in dates}
        if len(years) > 1:
            warnings.append(
                "Events span multiple years: " + ", ".join(map(str, sorted(years)))
            )

        days = [
            layout_day(
                day,
                grouped[day],
                settings,
                scale,
                float(metrics["timeline_width"]),
                warnings,
            )
            for day in dates
        ]

        pages = paginate(
            days,
            float(metrics["body_limit"]),
            float(settings["row_gap"]),
        )

        ticks = []
        tick = math.ceil(day_start / 60) * 60
        while tick <= day_end:
            ticks.append(
                {
                    "left": round((tick - day_start) * scale, 3),
                    "label": minute_label(tick),
                }
            )
            tick += 60

        likely_year = Counter(day.year for day in dates).most_common(1)[0][0]

        output = {
            "document": {
                "title": document_settings.get(
                    "title",
                    f"King's Week Schedule {likely_year}",
                ),
                "subtitle": document_settings.get("subtitle", derived_subtitle(dates)),
                "debug": bool(settings["debug"]),
            },
            "metrics": metrics,
            "ticks": ticks,
            "pages": pages,
        }

        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(output, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

        for warning in warnings:
            print(f"warning: {warning}", file=sys.stderr)

        print(
            f"Wrote {args.output}: {len(events)} events, "
            f"{len(dates)} days, {len(pages)} pages; "
            f"{metrics['orientation']} A5"
        )
        return 0

    except (
        LayoutError,
        OSError,
        tomllib.TOMLDecodeError,
    ) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
