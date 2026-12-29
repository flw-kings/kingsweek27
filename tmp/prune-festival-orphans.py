from datetime import datetime
from pathlib import Path
import shutil
import sys

sys.path.insert(0, "scripts")
import sync_events


apply = "--apply" in sys.argv
csv_path = Path("data/events.csv")
content_root = Path("content/events")

events = sync_events.read_events(csv_path)
existing_pages = sync_events._existing_pages(content_root)
csv_ids = {event.id for event in events}

orphans = [
    page
    for page in existing_pages
    if page.event_id not in csv_ids
]

print(f"CSV occurrences: {len(events)}")
print(f"Existing event bundles: {len(existing_pages)}")
print(f"Orphaned bundles: {len(orphans)}")

for page in orphans:
    print(f"  - {page.slug} ({page.event_id})")

if not orphans:
    print("Nothing to move.")
    raise SystemExit(0)

if not apply:
    print("\nDry run only. Re-run with --apply to move these bundles to a backup.")
    raise SystemExit(0)

backup = (
    Path.home()
    / f"festival-orphan-backup-{datetime.now():%Y%m%d-%H%M%S}"
)
backup.mkdir(parents=True)

for page in orphans:
    source = page.path.parent
    destination = backup / page.slug

    if destination.exists():
        raise RuntimeError(f"Backup destination already exists: {destination}")

    shutil.move(str(source), str(destination))

print(f"\nMoved {len(orphans)} orphaned bundles to: {backup}")
print("No backup files were deleted.")
