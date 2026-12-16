# tracescript

The `tracescript` tools write chronological, non-linear stories as paged comic and manga scripts. Each panel is placed in
story time (now, past, future, meanwhile, dream, loop) and linked to the earlier panel it follows (NEXT, FLASHBACK,
FLASHFORWARD, CONCURRENT, PERSPECTIVE).

- Call `plan_story` first to see the story times a brief moves through. It needs no model.
- Call `write_script` to write the script. Lines the user puts in quotes are kept word for word.
- Pass the `script` object it returns, unchanged, to `story_graph`, `render_script` or `check_script`.
- Show the user the screenplay (`render_script` with `screenplay`) rather than the raw JSON, unless they ask for it.
