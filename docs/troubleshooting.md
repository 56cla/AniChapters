# Troubleshooting

## Cached data and XML files

Open **More → Clear cache and XML files**. Theme downloads, covers and catalog data are selected initially. Automatic analysis results are optional. Confirmed timings and watcher history are retained.

Select exports or restore backups separately. The dialog lists files registered by AniChapters v7.0 and matching older files beside episodes in the active list. Check paths before confirming, especially for older files. Older exports saved elsewhere are not scanned. Removing a backup prevents restoring the previous chapter list. XML export and restore backups are persistent by design.

## Video review

The Linux launcher defaults to CPU frame conversion on X11 to avoid the graphics crash seen in an emulated Mesa environment. To override the default, set QT_XCB_GL_INTEGRATION before launching. If playback fails, report your display server, codecs and desktop environment.

## Missing detection

Check the season, episode number and language. Open Needs review to inspect uncertain matches. Existing embedded chapters never supply automatic timings.

## Missing media tools

Check that ffmpeg, ffprobe, mkvmerge, mkvextract and mkvpropedit are on PATH. Restart AniChapters after installing them.
