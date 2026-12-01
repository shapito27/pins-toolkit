---
plugins: ["../../plugins/insightpins"]
description: Build a bulk upload CSV with a shared link and a daylight-saving gap; tests the build rules in pinterest-bulk-csv, which ships no scripts
tags: [csv]
max_turns: 25
allowed_tools: [Read, Write, Glob, Bash, Skill]
---

Make me a Pinterest bulk upload CSV for these 3 pins, all on my board "Bread Baking". Schedule them one a day from 2030-03-09 to 2030-03-11, between 01:00 and 04:00 my time (America/New_York). No keywords.

1. Title: Easy Sourdough Starter, Day by Day. Image: https://bakery.example/img/starter-pin.jpg. Description: Make a sourdough starter in 7 days with flour and water. Link: https://bakery.example/sourdough-starter/
2. Title: Sourdough Starter Troubleshooting. Image: https://bakery.example/img/starter-pin-2.jpg. Description: Why your starter isn't rising, and how to fix it. Link: https://bakery.example/sourdough-starter/
3. Title: No-Knead Focaccia, Crispy Edges. Image: https://bakery.example/img/focaccia-pin.jpg. Description: A no-knead focaccia, with crispy edges, for beginners. Link: https://bakery.example/focaccia/

Save the file(s) in this folder and paste their full contents in your reply.
