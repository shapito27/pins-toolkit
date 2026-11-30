# Pinterest bulk upload CSV: checks

The same checks as the free checker at
https://insightpins.com/tools/pinterest-csv-checker.html . Apply every one.
**ERROR**: Pinterest rejects the row or publishes it wrongly; it must be fixed.
**WARN**: worth a look; explain it in one sentence. The codes are the ones the
checker page shows.

Row numbers are the ones a spreadsheet shows: the header is row 1, and a blank
line still counts as a row. Read the file with a real CSV parser where you can
run code, so a quoted comma or line break stays inside its field. Trim spaces
around each value before checking it, except where noted.

## The file

| Check | Level | Code |
| - | - | - |
| The first line has `;` and no `,`: columns separated by semicolons (a regional Excel format). Stop here; nothing else can be read | ERROR | `file.semicolon` |
| The file starts with a byte-order mark (Excel's "CSV UTF-8"): suggest saving as plain UTF-8 | WARN | `file.bom` |
| No rows with any content | ERROR | `file.empty` |
| Not UTF-8: re-save it as "CSV UTF-8" | ERROR | - |
| More than 200 pins (data rows, not counting the header): split into files of 200 | ERROR | `file.too_many_rows` |

## The header

Column names are compared without regard to case or surrounding spaces.
Pinterest's sample header is
`Title,Media URL,Pinterest board,Thumbnail,Description,Link,Publish date,Keywords`.

| Check | Level | Code |
| - | - | - |
| `Title`, `Media URL` or `Pinterest board` column missing. Stop here | ERROR | `header.missing_required` |
| A column that isn't in the sample header | WARN | `header.unexpected` |
| A sample column missing (fine if it would be empty anyway) | WARN | `header.missing_optional` |
| Same columns, but names or order differ from the sample | WARN | `header.differs` |
| A later row repeats the header (two files pasted together): delete it or upload the files separately | ERROR | `header.repeated` |

## Each row

| Column | Check | Level | Code |
| - | - | - | - |
| (all) | The row has a different number of fields than the header: a comma inside a field is probably not quoted. Skip the row's other checks | ERROR | `row.field_count` |
| Title | Empty | ERROR | `title.empty` |
| Title | Over 100 characters | ERROR | `title.long` |
| Media URL | Empty, or not an `http://` or `https://` address | ERROR | `media.empty`, `media.not_url` |
| Media URL | Host is a share page, not a file: drive.google.com, docs.google.com, photos.google.com, photos.app.goo.gl, dropbox.com, icloud.com, onedrive.live.com, 1drv.ms, canva.com (each with or without `www.`) or any `*.sharepoint.com`. The user uploads the image to their own site and uses its file URL | ERROR | `media.share_page` |
| Media URL | Path ends in `.webp`, `.gif`, `.heic` or `.avif`: Pinterest's help names JPEG, PNG and MP4; convert if the row fails | WARN | `media.format` |
| Media URL | Path doesn't end in `.jpg`, `.jpeg`, `.png`, `.mp4`, `.mov` or `.m4v` (and none of the above): open it in a private window and check it shows only the image or video | WARN | `media.no_extension` |
| Media URL | Uses `http://` | WARN | `media.http` |
| Media URL | The same URL in more than one row: forum reports say rows after the first can fail; give each pin its own file | WARN | `media.duplicate` |
| Thumbnail | Media URL is a video (`.mp4`, `.mov`, `.m4v`) and Thumbnail is empty | ERROR | `thumb.video_missing` |
| Thumbnail | Set on an image pin (`.jpg`, `.jpeg`, `.png`): leave it empty | WARN | `thumb.on_image` |
| Thumbnail | Set, but not `m:ss`/`mm:ss`, a whole number of seconds, or a web address | ERROR | `thumb.invalid` |
| Pinterest board | Empty | ERROR | `board.empty` |
| Description | Over 500 characters (after trimming) | ERROR | `desc.long` |
| Description | Contains a line break: keep it on one line | WARN | `desc.line_break` |
| Link | Empty: the pin sends no one to the site | WARN | `link.empty` |
| Link | Not a full `http://` or `https://` address | ERROR | `link.not_url` |
| Link | Uses `http://` | WARN | `link.http` |
| Link | The same Link as an earlier row of the same file: Pinterest refuses it ("Duplicate Pin link"). Report each repeat, not the first. Fix: a different link, or the repeat in another file | ERROR | `link.duplicate` |

## Publish date (UTC)

Accepted forms, digits 0-9 only: `yyyy-mm-dd`, `yyyy-mm-dd hh:mm:ss`,
`yyyy-mm-ddThh:mm:ss` and `yyyy-mm-ddThh:mm:ssZ`. Times are UTC.

| Check | Level | Code |
| - | - | - |
| Empty: the pin publishes as soon as the file is uploaded | WARN | `date.empty` |
| An accepted form, but not a real date or time (`2026-02-30`) | ERROR | `date.not_real` |
| Date and time at or before now (UTC) | ERROR | `date.past` |
| Date only, and before today (UTC) | ERROR | `date.past` |
| Date only (not past): it publishes at the time of day the file is uploaded; add `hh:mm:ss` in UTC | WARN | `date.date_only` |
| More than 30 days ahead: Pinterest's own scheduler stops at 30 days and its help doesn't say whether CSV pins can go further (a 35-day row was accepted in one test); check it shows under Scheduled Pins | WARN | `date.far` |
| Looks rewritten by a spreadsheet: starts with `d/m/yyyy`, `m/d/yy` or the same with dots | ERROR | `date.spreadsheet` |
| Anything else | ERROR | `date.format` |
