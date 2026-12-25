# Installation

Choose the asset for your platform from the matching release. Compare your download with `SHA256SUMS` before installing.

### Windows x64

Run the unsigned setup, select your shortcuts and choose **Launch AniChapters** on the last page. Install FFmpeg (including ffprobe) and MKVToolNix (mkvmerge, mkvpropedit and mkvextract). The app checks PATH, its own folder and the usual Windows MKVToolNix location.

### Linux x86_64

For Debian 12 or Ubuntu 24.04 desktops, use the **amd64.deb** package. From the download directory, run the following commands with just one version of the package present.

```sh
sudo apt install ./AniChapters-*-amd64.deb
anichapters
```

The package adds an application menu entry and pulls in FFmpeg and MKVToolNix. Remove it with `sudo apt remove anichapters`.

For a portable installation, use the **AppImage** on a recent glibc desktop. Install FFmpeg, MKVToolNix and the Qt platform libraries first. On Ubuntu 24.04, start with the following commands.

```sh
sudo apt install ffmpeg mkvtoolnix libxcb-cursor0 libopengl0 libxkbcommon-x11-0 libxcb-icccm4 libxcb-keysyms1 libxcb-render-util0 libxcb-xinerama0
chmod +x AniChapters-*-x86_64.AppImage
./AniChapters-*-x86_64.AppImage
```

Without FUSE, append `--appimage-extract-and-run` to the launch command. Both Linux builds bundle Python and PySide6.

## Start at login

On Linux, enable **Settings → Automation → Start at login**. Keep your AppImage at a stable path. If you move it, disable and enable this setting again. Debian installations use the system launcher. To remove a stale entry, delete only `anichapters.desktop` from your XDG autostart folder. Desktop support for tray icons varies.
