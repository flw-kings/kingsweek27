# Festival website

A Hugo website for dated festival event pages.

The site uses:

- A curated, public UTF-8 CSV file for event metadata.
- One Hugo leaf page bundle for each dated event occurrence.
- A Python script that creates and synchronises event pages.
- Markdown bodies that remain under the maintainer’s control.
- A small local Hugo theme with plain CSS.
- Python unit tests and optional Hugo build tests.

The current event data is fictional sample data. It is not a confirmed festival programme.

## Documentation

- [Public event CSV and maintenance guide](docs/events-csv.md)
- [Hugo documentation](https://gohugo.io/documentation/)

## Requirements

- Python 3.12 or newer.
- Hugo 0.128.0 or newer.
- Git.

Python dependencies are listed in `requirements.txt`. The site does not require Node, a JavaScript framework, a database, or a third-party Hugo theme.

The theme declares Hugo 0.128.0 as its minimum version. A specific Hugo version will be pinned when automated deployment is added.

## Initial setup

Run commands from the `website` directory.

Create and activate a virtual environment:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

On Windows, create the environment with `py -3.12 -m venv .venv` if appropriate. Activate it with:

```powershell
.venv\Scripts\Activate.ps1
```

Install Hugo using the [Hugo installation instructions](https://gohugo.io/installation/). The standard edition is sufficient because the site does not use Sass or Hugo asset pipelines.

## Generate event pages

The public event metadata lives in:

```text
data/events.csv
```

Generate or update the event pages with:

```bash
python scripts/sync_events.py
```

The script creates pages at:

```text
content/events/<slug>/index.md
```

It reports the numbers of created, updated, unchanged, and orphaned pages.

Commit the generated Markdown with the CSV changes. Deployment should use the committed content rather than regenerate it.

### Check without writing

```bash
python scripts/sync_events.py --check
```

This validates the CSV and compares it with the generated pages. It writes nothing.

Its exit codes are:

| Code | Meaning |
| --- | --- |
| `0` | The CSV is valid and generated pages are current. |
| `1` | The CSV is valid, but pages are missing or outdated. |
| `2` | Validation or synchronisation failed. |

A new or changed CSV commonly produces exit code `1` until the normal synchronisation command has been run.

## Content ownership

| Content | Where to edit it |
| --- | --- |
| Event metadata | `data/events.csv` |
| Description for a page that has not yet been created | The CSV `description` field |
| Description for an existing page | The Markdown body in its `index.md` |
| Event images and other bundle files | Beside the event’s `index.md` |
| Site configuration | `hugo.toml` |
| Appearance and templates | `themes/festival/` |

The generator manages YAML front matter. Manual front-matter edits are unsupported and will be overwritten.

For an existing page, the generator preserves:

- The complete Markdown body byte-for-byte.
- Images and other files in the page bundle.
- Other dated occurrences of the same production.

Changing the CSV `description` does not update an existing page. Edit that page’s Markdown body instead.

The generator never deletes content automatically. Removing a CSV row does not delete or reliably unpublish its existing page. Review reported orphans and handle retirement manually.

See [the CSV guide](docs/events-csv.md) before changing IDs, slugs, publication settings, or event descriptions.

## Local preview

Start Hugo’s development server:

```bash
hugo server
```

To include draft pages in the local build:

```bash
hugo server --buildDrafts
```

Hugo normally prints the local address, usually `http://localhost:1313/`.

Draft status does not make the source CSV private. Do not commit unapproved private information to the repository.

## Tests

Run the Python tests with:

```bash
python -m unittest discover -s tests -v
```

The tests use temporary directories and public-safe fixtures. They do not modify the repository’s real event content.

The Hugo site tests build a temporary copy of the site. They are skipped when Hugo is not installed.

To make a missing Hugo executable an error:

```bash
HUGO_REQUIRED=1 python -m unittest discover -s tests -v
```

If Hugo has a non-standard executable path, set `HUGO_BIN`:

```bash
HUGO_BIN=/path/to/hugo HUGO_REQUIRED=1 python -m unittest discover -s tests -v
```

## Production-style build

Validate the generated content and build the site with:

```bash
python scripts/sync_events.py --check
hugo --environment production --gc
```

Hugo writes the built site to `public/`. This directory is ignored by Git.

Draft events are excluded from the production build. Past events remain visible; there is no automatic upcoming-event filter.

Before committing changes, inspect the result:

```bash
git diff --check
git diff
```

Review both the public CSV and generated event pages. Check that no private names or contact details have been introduced.

## Project structure

```text
website/
  content/
    events/
      <slug>/
        index.md
        optional-image.jpg
  data/
    events.csv
  docs/
    events-csv.md
  scripts/
    sync_events.py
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

## Common maintenance commands

```bash
# Create or update pages after editing the public CSV.
python scripts/sync_events.py

# Confirm that committed generated content is current.
python scripts/sync_events.py --check

# Run automated tests.
python -m unittest discover -s tests -v

# Preview locally, including drafts.
hugo server --buildDrafts

# Build without drafts.
hugo --environment production --gc
```

## Replacing the fictional sample programme

Keep the test fixtures fictional. Replace the main CSV only when its contents are approved for the public repository.

The synchroniser does not delete the old sample bundles when their CSV rows disappear. Remove or retire those known sample pages through a separate, reviewed change before launch.

Do not seed real pages with outdated descriptions and expect later CSV edits to update them. Once a page exists, its Markdown body belongs to the maintainer.

## Deployment status

GitHub Actions and GitHub Pages deployment have not yet been configured in this repository.

The deployment workflow will be added as a separate step. It should:

1. Install the documented Python dependencies.
2. Run the tests.
3. Run `python scripts/sync_events.py --check`.
4. Build with a pinned Hugo version.
5. Deploy only after validation succeeds.

Deployment must not regenerate or mutate event Markdown.

The current `baseURL` in `hugo.toml` is a local-development placeholder. Review it when GitHub Pages is configured; do not invent a production domain.
