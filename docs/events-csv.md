# Public event CSV guide

`data/events.csv` is the source of truth for structured public event metadata.

Each row represents one dated event occurrence and produces one Hugo event page. The Markdown body of an existing page belongs to the maintainer, not the CSV.

This guide explains the schema, publication rules, ticketing behaviour, images, and common maintenance tasks.

## Public-information boundary

Treat the CSV, generated Markdown, and built website as public.

Include information only when it is approved and useful for the public event page. Do not include private names or contact details. In particular, do not add private organiser names, personal email addresses, telephone numbers, or private contact instructions.

Other event information may be published when the School has approved it. It must still fit the public schema or the reviewed public description. Do not paste operational workbook columns into the CSV or Hugo front matter.

`draft` and `listed = false` do not make repository content private:

- A draft is excluded from the production Hugo build, but its CSV row remains in the repository.
- An unlisted published event still has a public page available by direct URL.
- Neither setting is access control.

The maintainer prepares this CSV deliberately. There is no general workbook importer.

## Exact schema

The header must contain exactly these 20 columns, in this order:

```text
id,slug,title,start,end,venue,categories,summary,description,ticketed,price,ticket_url,ticket_notes,image,image_alt,status,listed,featured
```

The generator rejects:

- Missing or additional columns.
- A different column order.
- Rows with the wrong number of values.
- Invalid required fields.
- Duplicate IDs or slugs.

Do not export the operational workbook wholesale into this file.

## General CSV rules

- Save the file as UTF-8.
- Use commas as delimiters.
- Keep the exact header row.
- Use lowercase `true` and `false` for booleans.
- Leave optional blank fields empty.
- Quote values containing commas, double quotes, or newlines.
- Represent a double quote inside a quoted value as two double quotes.
- Check the Git diff after editing, especially when using spreadsheet software.

Spreadsheet software can change dates, Boolean capitalisation, encoding, and column formatting. ISO timestamps and strict Boolean values must survive the export unchanged.

## Field reference

### `id`

Required.

A stable, unique identifier for this dated occurrence.

- Do not derive identity from the title.
- Do not reuse an ID for a different event or a different dated occurrence.
- Do not use leading or trailing whitespace.
- Do not include control characters.
- Treat the ID as permanent after publication.

The generator rejects duplicate IDs. It also stops when an ID appears to have been moved unsafely between existing pages.

### `slug`

Required and unique.

The slug determines the content path and public URL:

```text
content/events/<slug>/index.md
```

Use lowercase letters, numbers, and single hyphens between alphanumeric segments.

Valid examples:

```text
open-air-music
summer-concert-2027
example-event-2
```

Invalid examples include uppercase letters, spaces, underscores, path separators, and `..`.

Do not automatically rename slugs when titles change. URL and directory migration requires separate manual review.

### `title`

Required public display text.

Titles may be repeated and may include suffixes such as `(Thursday)` and `(Friday)`. The site does not use titles as identifiers, join keys, filenames, or sources of dates.

Changing only the title does not change the event’s ID, slug, or content path.

### `start`

Required.

Use an ISO 8601 date and time with an explicit timezone offset:

```text
2027-06-24T19:30:00+01:00
```

Use the correct offset for the event date. For example, a June date in Britain normally uses `+01:00`, while a winter date normally uses `+00:00`.

The first version supports properly timed events only. It rejects:

- `TBC`
- `all day`
- Bare dates such as `2027-06-24`
- Date/times without a timezone offset
- Spreadsheet-formatted dates

Do not invent a time to pass validation. Resolve the public start time first.

### `end`

Optional.

Use the same ISO 8601 format as `start`. When supplied, it must be later than `start`:

```text
2027-06-24T21:00:00+01:00
```

Leave it blank when no public end time is available.

### `venue`

Optional public venue name.

Use the approved canonical spelling consistently. Venue values feed event links and venue groupings, so variations such as punctuation or abbreviations can create separate groups.

A blank venue is valid. Templates omit the venue label rather than displaying an empty value.

Wet-weather or operational location information should appear only when it is approved and useful for the public page.

### `categories`

Optional public categories separated by `|`:

```text
Music|Family
```

Use a single category without a separator:

```text
Music
```

Whitespace around category names is trimmed. Keep category names consistent so filters and category listings remain useful.

### `summary`

Optional short public summary for cards and listings.

Use concise plain text. Put the event’s most important distinguishing information first.

The summary is not a replacement for the complete event description.

### `description`

Optional Markdown containing the initial public description.

The field is used only when the generator first creates the page:

- With a description, it seeds the Markdown body.
- Without one, it inserts a short non-visible placeholder comment.

For an existing page:

- The generator does not re-import this field.
- Changing it does not change the page body.
- Edit the page’s Markdown body directly.

CSV descriptions can contain Unicode, quoted commas, double quotes, and multiline Markdown. Ensure multiline values are correctly quoted.

### `ticketed`

Required. Use exactly `true` or `false`.

This field means that tickets or booking are required to control attendance. It does not say whether the event costs money.

Examples:

- A free event requiring a reserved place: `true`.
- A paid event requiring a ticket: `true`.
- An event where people can attend without booking: `false`.

Do not infer price from this field.

### `price`

Optional public display text.

Treat it as text rather than a number or currency value. Examples include:

```text
Free
£10
£10; concessions £5
```

Use the public wording needed for the event. Quote the CSV value if it contains a comma.

A blank price does not mean an event is free. Likewise, `ticketed = false` does not mean it is free.

### `ticket_url`

Optional full public ticketing URL.

Use an appropriate HTTP or HTTPS URL:

```text
https://example.org/tickets/example-event
```

The generator rejects values such as:

- Relative URLs.
- `javascript:` URLs.
- URLs containing whitespace.
- URLs containing embedded usernames or passwords.

Supply this URL manually. Do not derive it from internal room-booking, contact, or Teams fields.

A ticketed event remains valid while its URL is unavailable. The page will show the booking requirement and any public notes without a ticket link.

### `ticket_notes`

Optional public ticket or booking information.

Use it for information visitors need, such as an approved concession, allocation, collection instruction, or alternative booking method.

Do not use it for private names, contact details, internal holds, staffing notes, or unresolved operational questions. Review each note as public copy before committing it.

### `image`

Optional safe image path relative to the event’s page bundle.

For this bundle:

```text
content/events/example-event/
  index.md
  example-event.jpg
```

use:

```text
example-event.jpg
```

The generator rejects unsafe values, including:

- Absolute paths.
- Parent-directory traversal such as `../private.jpg`.
- Backslashes.
- Windows drive paths.
- Empty, `.` or `..` path segments.

The generator preserves image files during later synchronisations. It does not copy or manage the image itself.

Preview the event after adding an image to confirm that Hugo finds the resource.

### `image_alt`

Optional public alternative text.

For an informative image, write concise alt text that communicates its purpose or relevant content. Do not include private names or contact details.

For a decorative image, leave `image_alt` blank. The template then produces an empty `alt` attribute so assistive technology can ignore the image.

Do not repeat nearby text unnecessarily or begin with phrases such as “Image of” unless that wording adds useful context.

### `status`

Required. Use one of:

- `draft`
- `published`
- `cancelled`

A draft event receives Hugo’s `draft: true` front matter. Drafts do not appear in the production build.

Use `cancelled` for an event that will not take place. Published and cancelled pages both receive appropriate public cancellation behaviour when applicable.

### `listed`

Required. Use exactly `true` or `false`.

This controls discovery independently of whether the page itself is published.

When `listed = false`, the event is omitted from:

- The main timetable.
- Homepage event sections.
- Featured-event sections.
- Category listings.
- Venue listings.

A published unlisted page remains public by direct URL. Do not use this setting for confidential or embargoed information.

### `featured`

Optional. Use exactly `true` or `false`, or leave it blank.

A blank value means `false`.

Featuring affects only events that are otherwise eligible for listing. It does not override `draft` status or `listed = false`.

## Example row

This example is fictional:

```csv
id,slug,title,start,end,venue,categories,summary,description,ticketed,price,ticket_url,ticket_notes,image,image_alt,status,listed,featured
"example-20270624-thu","example-event-thursday","Example Event (Thursday)","2027-06-24T19:30:00+01:00","2027-06-24T21:00:00+01:00","Festival Hall","Music|Family","A short public summary.","A longer public description.","true","£10","https://example.org/tickets/example-event","","","","published","true",""
```

Do not copy its date, venue, URL, or other values into a real event without reviewing them.

## Publication and listing behaviour

| `status` | `listed` | Behaviour |
| --- | --- | --- |
| `draft` | Either | Generate Hugo draft content, but no production page or production listing. |
| `published` | `true` | Public page and inclusion in relevant listings. |
| `published` | `false` | Public direct-access page, omitted from event discovery and listings. |
| `cancelled` | `true` | Public page and listings, with a clear cancellation notice. |
| `cancelled` | `false` | Public direct-access cancellation page, omitted from listings. |

Additional rules:

- Event listings are ordered by `start`, not title.
- Past events remain visible.
- There is no automatic upcoming or past-event filtering.
- `featured` cannot make an unlisted or draft event eligible for featuring.

## Ticket and price presentation

Ticket requirement, price, ticket URL, and notes are independent.

The event template follows these rules:

- `ticketed = true` displays **Tickets required**.
- When a ticket panel is shown and `ticketed = false`, it displays **No booking required.**
- A nonblank `price` displays independently.
- A nonblank `ticket_url` displays a **Get tickets** link.
- Public `ticket_notes` display without requiring a URL.
- If `ticketed = false` and price, URL, and notes are all blank, the ticket panel is omitted.

| Intended state | Example values | Expected presentation |
| --- | --- | --- |
| Free, tickets required | `ticketed = true`, `price = Free` | Tickets required and Price: Free. |
| Paid, tickets required | `ticketed = true`, `price = £10` | Tickets required and Price: £10. |
| Free, no booking required | `ticketed = false`, `price = Free` | No booking required and Price: Free. |
| No booking and no public price statement | `ticketed = false`, other ticket fields blank | No ticket panel. |
| Ticketed, URL not yet available | `ticketed = true`, blank URL | Booking requirement and any price or notes, without a link. |
| Public notes without a URL | `ticketed = true`, nonblank notes, blank URL | Booking requirement and notes. |

The site does not invent states such as “Sold out”, “Booking open”, or “Free entry” without source data.

## Repeated dates and independent pages

Every dated occurrence needs its own row, including:

- Its own stable ID.
- Its own unique slug.
- Its own display title.
- Its own start and optional end.
- Its own metadata.
- Its own independent Markdown page.

For example, Thursday and Friday performances must not share a page or inherit a description from one another.

After creation, editing one occurrence’s Markdown body does not affect another occurrence. Updating one occurrence’s CSV metadata must not change the other occurrence.

## Generated-page ownership

The generator manages approved public metadata in YAML front matter. It adds a comment explaining this at the top of each generated file.

For a new page, it:

1. Creates the event bundle if needed.
2. Writes managed front matter.
3. Seeds the body from `description`, if present.
4. Otherwise inserts a non-visible placeholder comment.

For an existing page, it:

1. Replaces managed front matter.
2. Preserves the entire Markdown body byte-for-byte.
3. Preserves images and all other bundle files.
4. Avoids rewriting the file if nothing changed.

Manual front-matter edits are unsupported. Make metadata changes in the CSV instead.

## Common workflows

Run these commands from the `website` directory.

### Add an event

1. Add one row with a new stable ID and unique slug.
2. Supply a valid start time and the required Boolean and status fields.
3. Add the initial public description if available.
4. Run:

   ```bash
   python scripts/sync_events.py
   ```

5. Inspect the generated page and Git diff.
6. Add or refine the Markdown body and any image.
7. Preview the site locally.
8. Change the publication settings only when the event is approved.

### Change event metadata

1. Edit the relevant CSV fields.
2. Leave the generated Markdown front matter alone.
3. Run:

   ```bash
   python scripts/sync_events.py
   ```

4. Check that only the intended pages changed.

### Edit an existing description

Edit the Markdown body after the second `---` line in:

```text
content/events/<slug>/index.md
```

Do not expect changes to the CSV `description` field to reach an existing page.

Run the synchroniser if metadata also changed. The body will remain intact.

### Add another date for the same production

Create a new row with a new ID, slug, and date. Do not copy the existing row’s ID or slug.

The generator will create an independent page. Copy descriptive text manually if useful, then review it for the new occurrence.

### Publish an event

When its public content is approved:

1. Set `status` to `published`.
2. Set `listed` according to the intended discovery behaviour.
3. Set `featured` only if appropriate.
4. Run the synchroniser and review the generated page.

### Keep a public page out of listings

Use:

```text
status = published
listed = false
```

The direct page remains public. This is not access control.

### Cancel an event

Set `status` to `cancelled`.

Choose `listed` according to whether the cancellation should remain visible in listings. Run the synchroniser and check the cancellation notice on the built site.

### Withdraw or retire an event

To withhold an event from the production build before publication, use `status = draft`.

Removing only its CSV row is not a deletion or unpublishing workflow. The existing page remains in the repository and can still be built according to its existing front matter.

The synchroniser reports generated pages whose IDs are absent from the CSV as orphans. It never deletes them. Permanent removal requires a separate, reviewed manual change that considers public URLs and other content.

### Change a title

Edit only the CSV `title` and run the synchroniser. The ID, slug, directory, and URL remain unchanged.

### Change an ID or slug

Do not treat this as a routine metadata edit.

The generator detects unsafe ID and slug changes and requires manual intervention. It does not silently move, duplicate, or replace pages. Review URL continuity, existing content, images, and any required redirects before attempting a migration.

## Validation and review

After editing the CSV, run:

```bash
python scripts/sync_events.py
python scripts/sync_events.py --check
python -m unittest discover -s tests -v
hugo --environment production --gc
git diff --check
git diff
```

The Hugo tests are skipped if Hugo is unavailable unless `HUGO_REQUIRED=1` is set. See the README for details.

The generator validates the complete CSV before writing event content. Invalid CSV causes no partial content update. It also stops safely on malformed or unrecognisable existing front matter.

Repeated synchronisation runs are idempotent. Unchanged files are not rewritten.

Before committing, check:

- The header still contains exactly the 20 approved columns.
- Dates and timezone offsets are correct.
- Ticket requirement and price have not been conflated.
- Public links work and use appropriate URLs.
- Venue and category spelling is consistent.
- Existing descriptions and images remain intact.
- No private names or contact details have been introduced.
- Only intended pages changed.
- Orphans have been reviewed rather than ignored.

## Editorial checklist

Follow the School’s organisational style guide when writing titles, summaries, descriptions, ticket notes, and alt text.

### Language and review

- Use plain, familiar language.
- Use active voice where practical.
- Keep digital sentences concise, averaging about 15 words and avoiding sentences over 25 words where possible.
- Put essential information first.
- Avoid ambiguity, double negatives, and unnecessary detail.
- Check that content is appropriate, complete, consistent, and correct.
- Arrange proofreading by at least two colleagues before publication.
- Do not rely on emojis to convey meaning.

### School terminology

- Use **The King’s School Canterbury** on first reference where appropriate, with no comma between “School” and “Canterbury”. Use **King’s** afterwards.
- Use **the School**, **the Cathedral**, and **the Precincts** with the specified capitalisation when referring to those particular places.
- Write **St Augustine’s** with its apostrophe.
- Use **pupils**, not **students**, when referring to pupils at King’s.
- Use **Sixth Form**, not **6th Form**.
- Use the year-group names **Shell**, **Remove**, **Fifth**, **6b**, and **6a**, with lowercase `b` and `a`.
- Write **A levels**, not **A-levels**.
- Avoid the acronyms JKS, KSC, and IC in external content.
- Check apostrophes and canonical spelling in venue and House names.

### Final event-page proofread

Check each event’s:

- Title and public description.
- Date, start time, end time, and timezone.
- Venue and categories.
- Price, booking requirement, ticket link, and public notes.
- Image and alternative text.
- Publication, listing, and featuring settings.
- Cancellation wording, where applicable.
- Compliance with the public-information boundary.
