# Detection and review

Keep both saves a separate MKV. Replace original requires confirmation and supports MKV, MP4, MOV and M4V. For MP4-family files, FFmpeg remuxes streams without re-encoding, checks tracks, duration and chapters, then replaces the source. This needs temporary space for one file. Container-specific metadata may change. The adjacent XML backup covers chapters only. AVI, WebM, M2TS, MTS, TS, FLV, WMV, MPG and MPEG use Keep both. Support depends on codecs, stream types and availability of FFmpeg and MKVToolNix.

**More > Clear all** clears lists and the saved session. It leaves your videos in place.

## Keyboard shortcuts

| Shortcut | Action |
| --- | --- |
| Ctrl+O / Ctrl+Shift+O | Add files / folder |
| Ctrl+F | Search AnimeThemes |
| Ctrl+Enter | Analyze all |
| Ctrl+R | Review selected episode |
| Ctrl+M | Merge ready episodes or open the output folder |
| Ctrl+E | More save options |
| Ctrl+, | Settings |

## Episode ranges

Resuming analysis reuses recent episode ranges for up to six hours. Selecting the title again refreshes the catalog immediately. When a title is selected, the app shows the episode ranges returned by AnimeThemes. An entry starting at episode 2 cannot supply an opening in episode 1, even through a neighbouring episode or a cached automatic detection. Missing, unknown or malformed ranges do not prove an opening or ending is absent. The app preserves manually confirmed edits. Scheduled songs still require an audio match before their times can be trusted. Uncertain matches remain in **Needs review**.

## Detection and limits

For episodes at least 20 minutes long with a selected catalog, the first pass compares the first 3 minutes 5 seconds and last 5 minutes 10 seconds with the theme recordings. Only an unresolved side needs more decoding. The extended opening search runs to about minute 15 with room for the song to finish. The extended ending search runs back to that split. Offline season matching starts with up to six minutes from the beginning and seven minutes from the end. The analyzer compares changes in the audio spectrum every 100 ms and checks agreement across multiple parts of each reference before assigning its duration.

A recurring scene needs a strong match and a compatible duration. For an unusual ending, sustained music, quiet audio boundaries and a series of text-on-dark video keyframes must agree. If a listed opening has no match, the app can also check English subtitle timing and the independently detected ending before marking the opening absent. A missing subtitle track alone proves nothing. Weak matches, unusual cuts and unknown songs may still need review. Scores are heuristic. Manual confirmations take precedence.
