# Storage and community

The v7 session, downloaded covers, theme references and SQLite library are kept under `%APPDATA%/AniChapters` on Windows and `~/.config/AniChapters` on Linux. Set `ANICHAPTERS_HOME` to choose a separate test directory. The local session contains absolute paths. The v6 database remains untouched.

The app works locally without a Supabase account. Automatic uploads and community lookups are off by default.

### Optional Supabase connection

1. Open **Supabase**, paste the project link and publishable key, and choose **Connect**. The button checks the number of rows without sending any episodes. It cannot check write access.
2. The project owner can run [supabase_setup.sql](../database/supabase/supabase_setup.sql) once in SQL Editor to enable new entries. The same script is available under **Copy setup SQL**. It keeps existing rows in `shared_chapters` and adds the video duration column if missing. Other tables remain unchanged. The older setup and read-only protection scripts are superseded for this workflow.
3. Turn on **Check saved chapters before analyzing audio**. Choose the correct AnimeThemes result. Local matches and matching archive entries skip audio decoding, including in mixed batches. Shared results carry a **DB** label and require confirmation before merging because the original format has no audio fingerprint. **More → Analyze this episode again** bypasses saved results.
4. **Save ready results after each analysis** sends automatic matches directly to `shared_chapters`. **Save results now** retries pending entries for this project. **More → Share reviewed timing** can add a confirmed episode. The app uses the selected title's linked AniList ID. If it cannot resolve that ID, it keeps the results local. Private file paths, audio fingerprints and video files stay on the device.

### Archive format and permissions

The database supplies `id`, `use_count`, `created_at` and `updated_at`. The app supplies `anime_id`, `anime_title`, `season_number`, `episode_number`, `chapters_json`, `confidence` and `video_duration_ms`. Each chapter contains a name, source and timestamp in milliseconds. The standard archive labels are Prologue, Opening, Episode, Ending and Epilogue. Personal labels remain local.

The archive keeps the first submission for each anime ID, season and episode. Subsequent releases cannot replace it. Desktop roles may read entries and add new episodes. They cannot update or delete entries under the supplied setup. Anyone with the public project connection can still submit a new episode. Consider authenticated contributions and quotas before public distribution. Keep privileged keys off the desktop.
