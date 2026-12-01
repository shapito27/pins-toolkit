# Render warnings

`render_pin` returns a `warnings` list when something may be wrong. Each has a `code` and a
`message`. Every render counts against the daily limit, so re-render only when a warning shows a
real problem in the preview, and never twice for the same warning. When the fix changes only the
photo controls, the text sizes, `overlay_strength` or the palette, pass `fix_of` with the pin's
`render_id` so it doesn't use a render (see "Free fixes" below).

| Code | What it means | What to do |
| - | - | - |
| `TITLE_CLAMPED` | The title is cut off even at the smallest size. | Always fix: shorten the headline. |
| `DESCRIPTION_CUT` | The subtitle (or the end of the title) is longer than the template shows. | Shorten the subtitle, or choose a template with more room. |
| `LIST_ITEMS_CUT` | On `numbered-steps` or `checklist`, some list items were left off (only so many fit at this text size) or cut short. The message says which. | Give fewer items, shorten the long ones (about 45 characters), or use a smaller `text_size`. |
| `TITLE_SHRUNK` | The title was shrunk well below the requested size to fit. | Shorten the headline if it now looks small in the preview. |
| `TITLE_SMALL` | The title uses only a small part of its room. | Re-render with `text_size: "auto"`. It doesn't fire on every template (for example `recipe-card`), so judge the title size in the preview too, and use "auto" from the first render. |
| `IMAGE_CROPPED` | Only part of the photo is visible (for example a wide photo in a tall frame). It is raised while `image_focus` is the default centre or `"auto"`, and not once you set a point or side yourself. | Look at the preview. If the subject is in view, keep the pin. If it is cut off, move it with `image_shift` and `fix_of` (see "Free fixes"; use `image_focus` or `"auto"` on a first render); to show more of the photo, use `image_fit: "contain"`, a panel template or another photo. `image_focus` only chooses which part shows, not how much. |
| `IMAGE_UPSCALED` | A small photo is enlarged a lot, so it may look soft. | Prefer a larger photo from `image_details` or a template with a smaller photo area. Fine to keep if the preview looks sharp enough; lower `image_zoom` if you raised it. |
| `SUBTITLE_HIDDEN` | The template has no subtitle, so the description isn't shown. | Expected if you chose that template on purpose; otherwise pick one with `supports_subtitle: true`. No re-render needed just for this. |
| `IMAGE_IGNORED` | The template has no photo (`uses_photo: false`). | Expected for text-only templates. |
| `EXTRA_IMAGES_IGNORED` | Extra photos were sent to a one-photo template, or more photos than a collage has boxes (`photo_slots`), so the last ones are not shown. | Use a template with `uses_extra_images: true` and enough `photo_slots`, or leave the extras out next time, and don't count the unused photos as on the pin. |
| `PHOTOS_REPEATED` | Some photo boxes show the same photo: too few photos for the template, or one given twice. | In the report, say how many different photos the pin shows, never more. If the user has more photos, add them; otherwise it is fine to keep, or pick a template with fewer photo boxes. |
| `LAYOUT_UNSETTLED` | The title size hadn't settled when the pin was captured. | Re-render only if the preview looks wrong. |
| `OVERLAY_LOW_CONTRAST` | `overlay_strength` is below 60 on a template whose text sits on the overlay, so the text may be hard to read on this photo. | Check the title and site name in the preview; if they are hard to read, raise `overlay_strength` (or leave it at 100). |
| `LOW_CONTRAST` | The title, subtitle or button is below 3:1 contrast on the chosen palette. The message names the element, the ratio and up to five palettes that work with the template (worked out with the same elements shown). | Re-render once with a palette the message names, or one from the template's `readable_palettes`. If the user chose the palette, keep it: hide what fails (`show_cta: false` for the button, `show_description: false` for the subtitle) or switch to a template whose `readable_palettes` has it, and tell them why. A failing title can only be fixed by another palette or template. |
| `SITE_NAME_FAINT` | The site name is below 4.5:1 contrast on the chosen palette (it is small text). It is raised only when another palette fixes it, and the message names up to five palettes where the site name reads and nothing else fails. | On a pin for the user's own site or product, fix it with `fix_of` and a palette the message names (free). A larger `site_name_size` helps the name read but doesn't clear the warning. On a pin about someone else's page, leave it. If the user chose the palette, keep it and say in one line that the domain will be faint. |
| `OVERLAY_IGNORED` | `overlay_strength` was set on a template without an overlay (`overlay: "none"`). | Nothing changed in the pin; leave the parameter out next time. No re-render needed. |

`image_focus`, `image_zoom` and `image_fit` apply to every photo in the pin and are meant for
single-photo templates; `side-panels` and the two lower `lifestyle-collage` tiles ignore them.

## Free fixes

Every render result has a `render_id`. To correct a defect in a pin you made in the last 30
minutes, render again with `fix_of` set to that `render_id` and every other argument the same: the
re-render is free when it changes only `image_focus`, `image_zoom`, `image_fit`, the text sizes,
`overlay_strength` or `palette_id`. The server allows 2 free fixes per pin and 10 a day, marks a
free one with `free_fix: true`, and refuses without charging when the change is not a fix. Use it
for your own corrections, not for variants the user asks for: a new template, text or photo is a
new pin, and a normal render.

**Moving the subject.** When the preview shows the subject cut off, pass `image_shift` with
`fix_of` instead of guessing a new `image_focus`: fractions of the frame, judged from the preview
(a bowl cut off at the bottom needs `{ "y": -0.15 }`; negative y moves the subject up, positive x
moves it right). Always measure from the newest render of the pin. `image_shift_applied` says how
far it moved; when it is less than asked, the photo's edge stopped it, so add `image_zoom` (120-150)
in the same call. `photo_window` in the result says which part of the photo shows. Don't nudge a
subject with `image_focus` `top`, `bottom`, `left` or `right`: they jump to the photo's edge. If
`fix_of` is refused (too old, or the pin's free fixes are used), pass the same `render_id` as
`shift_from` instead: that is a normal render and uses one from the limit.

`LOW_CONTRAST` judges only the title, subtitle and button against the palette's colours, and
`SITE_NAME_FAINT` the site name (servers from 0.30.0; older ones send neither it nor
`site_name_palettes`). Small labels (a category or badge) and any text that sits on the photo are
not judged, and neither is a site name drawn on the photo, so check them in the preview:
`template-colors.md` notes where the site name is faint, and `style-selection.md` explains the
contrast rules.
