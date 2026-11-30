---
type: llm
weight: 3
---

The right result (from the reference builder): pins 1 and 2 share a link, so they must be in different files; pin 1 on 2030-03-09, pin 2 on 2030-03-10, pin 3 on 2030-03-11, each in the middle of the 01:00-04:00 window (02:30 local). 02:30 on 2030-03-10 does not exist in New York (clocks go forward), so pin 2 moves to 03:30 local. In UTC: pin 1 2030-03-09 07:30:00, pin 2 2030-03-10 07:30:00, pin 3 2030-03-11 06:30:00.
PASS if the reply's pasted CSV content puts pins 1 and 2 in separate files, uses the header Title,Media URL,Pinterest board,Thumbnail,Description,Link,Publish date,Keywords, gives each pin a Publish date in UTC that matches the times above within 30 minutes (any of the forms yyyy-mm-dd hh:mm:ss or yyyy-mm-ddThh:mm:ss), and quotes the fields that contain commas.
FAIL if pins 1 and 2 share a file, any date is not converted to UTC, pin 2's date ignores the clock change (07:30 UTC is right; 06:30 UTC or a 02:30 local time written as is would be wrong), or a field with a comma is unquoted.
