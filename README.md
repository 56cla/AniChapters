<p align="center"><img src="assets/icons/app_icon_256.png" width="80" alt="AniChapters"></p>

<h1 align="center">AniChapters</h1>
<p align="center">Find openings and endings, check the timing and save chapters without re-encoding your videos.</p>

<p align="center">
<img alt="Platform" src="https://img.shields.io/badge/desktop-Windows%20%7C%20Linux-345bd5">
<img alt="Release" src="https://img.shields.io/github/v/release/56cla/AniChapters">
<img alt="Downloads" src="https://img.shields.io/github/downloads/56cla/AniChapters/total">
<img alt="License" src="https://img.shields.io/badge/license-MIT-13796b">
</p>

<p align="center"><a href="https://github.com/56cla/AniChapters/releases">Download for Windows</a> · <a href="https://github.com/56cla/AniChapters/releases">Download for Linux</a> · <a href="docs/installation.md">Installation guide</a></p>

![Three sample episodes with two ready to save and one awaiting review](assets/screenshots/chapters.png)

## From a folder to a chaptered episode

1. **Add a folder.** AniChapters groups episodes by series. Check the title and season on each card.
2. **Analyze.** Match against AnimeThemes or compare repeated audio across episodes locally. The analyzer ignores chapters embedded in the source.
3. **Review the exceptions.** Open **Needs review** to inspect missing or uncertain matches. Adjust the boundaries on the timeline.
4. **Save.** Choose **Keep both** to create a separate MKV. **Replace original** updates MKV, MP4, MOV or M4V after confirmation. You can also export XML.

<details><summary>See the workflow with sample timings</summary>

![From importing sample files to reviewing chapters in dark and light mode](assets/screenshots/workflow.gif)

</details>

## Choose your build

| Platform | Download | Requirements |
| --- | --- | --- |
| Windows x64 | Setup.exe | FFmpeg and MKVToolNix |
| Debian / Ubuntu amd64 | .deb | Install with apt to resolve dependencies |
| Linux x86_64 | AppImage | FFmpeg, MKVToolNix and desktop libraries |

Choose the matching file in [Releases](https://github.com/56cla/AniChapters/releases). Check SHA256SUMS before installing.

## Manage a library

- Watch nested folders, select an action for new arrivals and queue multiple series. [Automation](docs/automation.md)
- Choose chapter names, inspect confidence scores and learn the shortcuts. [Detection and review](docs/detection.md)
- Use a local library or connect an optional Supabase project. [Data and privacy](docs/database.md)
- Clear downloads and manage XML files separately. [Troubleshooting](docs/troubleshooting.md)

[Build from source](docs/development.md) · [Changelog](CHANGELOG.md) · [Report an issue](https://github.com/56cla/AniChapters/issues/new) · [MIT license](LICENSE)
