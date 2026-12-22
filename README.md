<!-- header:start -->
<p align="center"><img src=".github/assets/banner-en.png" alt="Perfora: Films, series and videos on your computer" width="100%"></p>

<p align="center">
<a href="https://github.com/vkardin/perfora/tree/builds"><img src="https://raw.githubusercontent.com/vkardin/vkardin/main/assets/readme/button-perfora-download-en.svg" height="46" alt="Download"></a>
</p>

<p align="center">Windows 10 and 11 · free<br>
<b>English</b> · <a href="README.ru.md">Русский</a> · <a href="README.uk.md">Українська</a></p>
<!-- header:end -->

**Perfora** downloads films, series and videos to a Windows computer: whole seasons at once, with the voice-over and quality you choose. The interface is in Russian.

## Install

The installer is in the [`builds`](https://github.com/vkardin/perfora/tree/builds) branch: `Perfora-<version>-setup.exe`. The portable version is `Perfora-<version>-win64.zip`.

Every push to `main` is built again.

## What it does

- **Online cinemas:** any site with an HDVB, Tortuga, Ashdi or another Playerjs player. Pick the season, the episodes and the voice-over, with no adverts.
- **Rezka** by whole seasons, with a choice of voice-over and quality.
- **YouTube, VK, Twitch** and hundreds of other sites through yt-dlp.
- A library with covers, download history, subscriptions to new episodes and seasons, and a converter.

## Building from source

```
py -m pip install PySide6 yt-dlp playwright HdRezkaApi beautifulsoup4 imageio-ffmpeg requests
py Perfora.pyw
```

Local build: `build_exe.bat`.

What changed between versions is written in [ИЗМЕНЕНИЯ.md](ИЗМЕНЕНИЯ.md) (in Russian).

## Feedback and support

- Bugs and ideas: [GitHub Issues](https://github.com/vkardin/perfora/issues)

<!-- project-family:start -->
## More programs

<p><a href="https://vkardin.github.io/video-glow/"><img align="top" width="50%" src="https://raw.githubusercontent.com/vkardin/vkardin/main/assets/readme/tile-video-glow-en.svg" alt="Video Glow: Soft light around the video, in the colours of the picture"></a><a href="https://vkardin.github.io/leveler/"><img align="top" width="50%" src="https://raw.githubusercontent.com/vkardin/vkardin/main/assets/readme/tile-leveler-en.svg" alt="Leveler: You hear the dialogue, explosions don’t blast"></a><a href="https://vkardin.github.io/snapt/"><img align="top" width="50%" src="https://raw.githubusercontent.com/vkardin/vkardin/main/assets/readme/tile-snapt-en.svg" alt="Snapt: A screenshot in one key, arrows right on top"></a><a href="https://vkardin.github.io/video-drift/"><img align="top" width="50%" src="https://raw.githubusercontent.com/vkardin/vkardin/main/assets/readme/tile-video-drift-en.svg" alt="Video Drift: Video in a small window above everything else"></a><a href="https://vkardin.github.io/koly/"><img align="top" width="50%" src="https://raw.githubusercontent.com/vkardin/vkardin/main/assets/readme/tile-koly-en.svg" alt="Коли Є: When the power goes off, and when it is back"></a><a href="https://vkardin.github.io/porih/"><img align="top" width="50%" src="https://raw.githubusercontent.com/vkardin/vkardin/main/assets/readme/tile-porih-en.svg" alt="Поріг: A courier’s route right to the door, with the intercom code"></a><a href="https://vkardin.github.io/blackoutmode/"><img align="top" width="50%" src="https://raw.githubusercontent.com/vkardin/vkardin/main/assets/readme/tile-blackoutmode-en.svg" alt="BlackoutMode: Your laptop lasts until the power is back"></a><a href="https://vkardin.github.io/tukk/"><img align="top" width="50%" src="https://raw.githubusercontent.com/vkardin/vkardin/main/assets/readme/tile-tukk-en.svg" alt="Tukk: Shake the phone, the flashlight is on"></a><a href="https://vkardin.github.io/klokko/"><img align="top" width="50%" src="https://raw.githubusercontent.com/vkardin/vkardin/main/assets/readme/tile-klokko-en.svg" alt="Klokko: A calm clock while your phone charges"></a><a href="https://vkardin.github.io/uni-homebot/"><img align="top" width="50%" src="https://raw.githubusercontent.com/vkardin/vkardin/main/assets/readme/tile-uni-homebot-en.svg" alt="UNI: Your home server answers in Telegram"></a></p>

<p align="center"><a href="https://vkardin.github.io/">All programs</a> · <a href="https://github.com/vkardin">github.com/vkardin</a></p>
<!-- project-family:end -->
