# King’s Week website

A Hugo website for King’s Week, providing:

- Event pages generated from a public CSV file.
- Event listings with search and day, venue, and category filters.
- Venue-grouped event listings and optional venue location descriptions.
- A web timetable and a downloadable A3 PDF timetable.
- A configurable homepage with a countdown, image rotator, quotations, and featured events.
- Python unit tests and Hugo build tests.
- Automated deployment to GitHub Pages.

The current event data is fictional sample data and is not a confirmed festival programme.

## Requirements

- Python 3.12 or newer.
- Hugo 0.128.0 or newer.
- Typst when building the printable timetable.
- Git.

Python dependencies are listed in `requirements.txt`. The site does not require Node, a JavaScript framework, a database, or a third-party Hugo theme.

For consistency with deployment, use the versions pinned in `.github/workflows/deploy.yml`:

- Hugo 0.173.2.
- Typst 0.13.1.

## Initial setup

Run commands from the `website` directory.

Create and activate a virtual environment:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

On Windows, create the environment with `py -3.12 -m venv .venv` if appropriate, then activate it with:

```powershell
.venv\Scripts\Activate.ps1
```

Install Hugo using the [Hugo installation instructions](https://gohugo.io/installation/). The standard edition is sufficient because the site does not use Sass or Hugo asset pipelines.

Install Typst using the [Typst installation instructions](https://github.com/typst/typst#installation) if you need to build the PDF locally.

## Event content

### Authoritative CSV

Public event metadata and event descriptions live in:

```text
data/events.csv
```

The CSV owns each event’s complete generated `index.md`, including both its YAML front matter and its Markdown body.

The CSV is public source data. Draft status does not make a CSV row private, so do not place unapproved or private information in it.

The header must contain exactly the expected 24 columns, in the existing order. Extra columns, missing columns, and malformed rows are rejected. UTF-8 is supported, including the optional byte-order mark added by some spreadsheet applications.

Important field rules include:

- `id` and `slug` must be unique.
- `id`, `slug`, `title`, `start`, `ticketed`, `is_wet_weather`, `status`, and `listed` are required.
- Slugs use lowercase letters, numbers, and hyphens.
- `start` must be an ISO 8601 date/time with a timezone offset, for example `2027-06-25T13:30:00+01:00`.
- When supplied, `end` must use the same format and be later than `start`.
- `ticketed`, `is_wet_weather`, and `listed` must be exactly `true` or `false`.
- `featured` and `new` may be blank or exactly `true` or `false`.
- `status` must be `draft`, `published`, or `cancelled`.
- Multiple categories are separated with `|`.
- Multiline descriptions and YouTube entries must be correctly quoted as CSV fields.

The website can display an event without an end time. The printable timetable, however, only includes published, listed events with both a valid start and end. Its events must also start and end on the same date and fit within the configured printable time range.

### Generate or update event pages

Run:

```bash
python scripts/sync_events.py
```

The script validates the complete CSV and plans all changes before writing anything. It then generates pages at:

```text
content/events/<slug>/index.md
```

It reports created, updated, unchanged, and deleted pages.

Generated event `index.md` files are ignored by Git. Do not edit them manually: front-matter and Markdown-body edits will be overwritten by the next synchronisation.

For each event:

- Front matter comes from the CSV metadata.
- The Markdown body comes from the CSV `description` field.
- Other files in the event’s page bundle are preserved.
- Removing a CSV row deletes that event’s generated `index.md`, but does not remove other bundle files or directories.
- Changing an existing event’s ID or slug may require manual removal or reorganisation of stale generated content before rerunning the script. The synchroniser deliberately refuses ambiguous replacements.

### Check without writing

```bash
python scripts/sync_events.py --check
```

This validates the CSV and compares it with the generated pages without writing or deleting anything.

Its exit codes are:

| Code | Meaning |
| --- | --- |
| `0` | The CSV is valid and generated pages are current. |
| `1` | The CSV is valid, but pages are missing or outdated. |
| `2` | Validation or synchronisation failed. |

A clean checkout normally has no generated event pages, so run the normal synchronisation command before expecting `--check` to pass.

### Publication and listing behaviour

- `draft` pages receive `draft: true` and are excluded from production Hugo builds.
- `published` pages are available normally.
- `cancelled` pages can remain public and display cancellation notices.
- `listed: false` excludes a non-draft event from event grids, filters, venue listings, and homepage features, but its direct page can still exist.
- `featured: true` selects an event for the homepage’s featured-events section, subject to the normal listing and draft rules.
- `new: true` displays the New tag.

### Wet-weather venues

The CSV contains `venue`, `wet_weather_venue`, and `is_wet_weather`.

When `is_wet_weather` is `true`, `wet_weather_venue` becomes the event’s effective venue. Templates use that effective venue for display, filtering, venue grouping, and venue links. The usual venue remains available separately for explanatory text.

## Other content ownership

| Content | Where to edit it |
| --- | --- |
| Event metadata and descriptions | `data/events.csv` |
| Generated event pages | Generated by `scripts/sync_events.py`; do not edit |
| Additional non-generated event bundle files | Beside the event’s generated `index.md` |
| Homepage welcome, countdown, and artwork settings | `content/_index.md` |
| Homepage rotating images and quotations | `data/hugo/homepage.yaml` |
| Venue location descriptions | `data/hugo/venues.yaml` |
| Printable timetable settings and event overrides | `data/layout.toml` |
| Site configuration | `hugo.toml` |
| Appearance and templates | `themes/festival/` |

Event display images referenced by the current templates are resolved below `static/images/events/`. Homepage image paths are relative to the `static/` directory.

The homepage’s visible festival date line is currently hard-coded in `themes/festival/layouts/index.html`; it is not derived from the event CSV.

## Venue location descriptions

Optional short venue descriptions are stored in:

```text
data/hugo/venues.yaml
```

Each key must exactly match the effective venue name used by the events:

```yaml
Green Court: "A short location description."

Birley's Playing Fields: "A short location description."
```

Empty or missing descriptions are not rendered. Extra YAML entries do not create venue sections by themselves: venue sections are still derived from listed, non-draft events.

Because wet-weather events use their effective venue, an alternate wet-weather venue needs its own entry if it should display a description.

## Timetables

### Web timetable

The web timetable is generated by Hugo from event content. It is ordered and grouped using each event’s `start` value, with `end` used for event duration where available.

### Printable PDF timetable

Generate the intermediate layout data with:

```bash
python scripts/layout.py
```

This reads:

- `data/events.csv`
- `data/layout.toml`

It writes:

```text
build/layout.json
```

`build/layout.json` is generated output and should not be edited manually.

Build the PDF with:

```bash
mkdir -p static/downloads
typst compile \
  --root . \
  scripts/timetable.typ \
  static/downloads/kings-week-timetable.pdf
```

The resulting path matches the download link on the timetable page. Generated PDFs in `static/downloads/` are ignored by Git.

## Local preview

Generate event pages, then start Hugo’s development server:

```bash
python scripts/sync_events.py
hugo server
```

To include draft pages locally:

```bash
hugo server --buildDrafts
```

Hugo normally prints the local address, usually `http://localhost:1313/`.

Build the PDF separately if you want to test its download link locally.

## Tests

Run the Python tests with:

```bash
python -m unittest discover -s tests -v
```

The tests use temporary directories and public-safe fixtures. They do not modify the repository’s real event content.

The Hugo site tests build a temporary copy of the site. They are skipped when Hugo is unavailable. To make a missing Hugo executable an error:

```bash
HUGO_REQUIRED=1 python -m unittest discover -s tests -v
```

If Hugo has a non-standard executable path, set `HUGO_BIN`:

```bash
HUGO_BIN=/path/to/hugo HUGO_REQUIRED=1 python -m unittest discover -s tests -v
```

Keep `tests/fixtures/hugo_site_events.csv` fictional; it is test data, not the public programme.

## Production-style build

From the `website` directory:

```bash
python scripts/sync_events.py
HUGO_REQUIRED=1 python -m unittest discover -s tests -v

python scripts/layout.py
mkdir -p static/downloads
typst compile \
  --root . \
  scripts/timetable.typ \
  static/downloads/kings-week-timetable.pdf

hugo --environment production --gc
```

Hugo writes the built site to `public/`, which is ignored by Git.

Before committing source changes, inspect them:

```bash
git diff --check
git diff
```

Review the public CSV and other content for accuracy and for accidentally introduced private information.

## Deployment

GitHub Actions deployment is configured in:

```text
.github/workflows/deploy.yml
```

The workflow runs on pushes to `main` and can also be started manually. It:

1. Checks out the repository.
2. Installs Python and the dependencies in `requirements.txt`.
3. installs the pinned Hugo and Typst versions.
4. Generates event pages from the CSV.
5. Runs the tests with Hugo required.
6. Generates the printable timetable.
7. Builds the production Hugo site.
8. Deploys the site to GitHub Pages.

Generated event pages and printable PDFs therefore do not need to be committed.

If the repository or GitHub Pages location changes, review `baseURL` in `hugo.toml`.

## Project structure

```text
website/
  .github/
    workflows/
      deploy.yml
  build/
    layout.json
  content/
    events/
      <slug>/
        index.md
        optional-additional-file
    timetable/
    venues/
    _index.md
    get-in-touch.md
  data/
    hugo/
      homepage.yaml
      venues.yaml
    events.csv
    layout.toml
  scripts/
    layout.py
    sync_events.py
    timetable.typ
  static/
    downloads/
    images/
  tests/
    fixtures/
      hugo_site_events.csv
    test_hugo_site.py
    test_sync_events.py
  themes/
    festival/
      layouts/
      static/
        css/
        js/
      theme.toml
  .gitignore
  hugo.toml
  README.md
  requirements.txt
```

## Replacing the fictional sample programme

Replace `data/events.csv` only when its contents are approved for the public repository. Keep the test fixture fictional.

After replacing the CSV:

1. Run `python scripts/sync_events.py` and review its created, updated, and deleted counts.
2. Review any remaining non-generated files in old event bundle directories.
3. Regenerate the printable layout and PDF.
4. Update homepage dates, countdown settings, welcome text, artwork, images, and quotations as needed.
5. Review venue names and complete `data/hugo/venues.yaml`.
6. Run the automated tests and inspect the built site.
