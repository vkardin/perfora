<!-- header:start -->
<p align="center"><img src=".github/assets/banner-ru.png" alt="Perfora: Фильмы, сериалы и видео у вас на компьютере" width="100%"></p>

<p align="center">
<a href="https://github.com/vkardin/perfora/tree/builds"><img src="https://raw.githubusercontent.com/vkardin/vkardin/main/assets/readme/button-perfora-download-ru.svg" height="46" alt="Скачать"></a>
</p>

<p align="center">Windows 10 и 11 · бесплатно<br>
<a href="README.md">English</a> · <b>Русский</b> · <a href="README.uk.md">Українська</a></p>
<!-- header:end -->

**Perfora** загружает фильмы, сериалы и видео на компьютер с Windows: целыми сезонами, с выбором озвучки и качества.

## Установка

Готовый установщик лежит в ветке [`builds`](https://github.com/vkardin/perfora/tree/builds): `Perfora-<версия>-setup.exe`. Переносная версия: `Perfora-<версия>-win64.zip`.

Каждый пуш в `main` собирается заново.

## Что умеет

- **Онлайн-кинотеатры:** любой сайт с плеером HDVB, Tortuga, Ashdi и другими на Playerjs. Сезон, серии и озвучка на выбор, без рекламы.
- **Rezka** целыми сезонами с выбором озвучки и качества.
- **YouTube, VK, Twitch** и сотни других сайтов через yt-dlp.
- Библиотека с обложками, история загрузок, подписки на новые серии и сезоны, конвертер.

## Из исходников

```
py -m pip install PySide6 yt-dlp playwright HdRezkaApi beautifulsoup4 imageio-ffmpeg requests
py Perfora.pyw
```

Локальная сборка: `build_exe.bat`.

Что изменилось в версиях, написано в [ИЗМЕНЕНИЯ.md](ИЗМЕНЕНИЯ.md).

## Обратная связь и поддержка

- Ошибки и идеи: [GitHub Issues](https://github.com/vkardin/perfora/issues)

<!-- project-family:start -->
## Другие программы

<p><a href="https://vkardin.github.io/video-glow/ru/"><img align="top" width="50%" src="https://raw.githubusercontent.com/vkardin/vkardin/main/assets/readme/tile-video-glow-ru.svg" alt="Video Glow: Мягкий свет вокруг видео в цвет кадра"></a><a href="https://vkardin.github.io/leveler/ru/"><img align="top" width="50%" src="https://raw.githubusercontent.com/vkardin/vkardin/main/assets/readme/tile-leveler-ru.svg" alt="Leveler: Диалоги слышно, взрывы не оглушают"></a><a href="https://vkardin.github.io/snapt/ru/"><img align="top" width="50%" src="https://raw.githubusercontent.com/vkardin/vkardin/main/assets/readme/tile-snapt-ru.svg" alt="Snapt: Скриншот одной клавишей, стрелки сразу поверх"></a><a href="https://vkardin.github.io/video-drift/ru/"><img align="top" width="50%" src="https://raw.githubusercontent.com/vkardin/vkardin/main/assets/readme/tile-video-drift-ru.svg" alt="Video Drift: Видео в окошке поверх всего остального"></a><a href="https://vkardin.github.io/koly/ru/"><img align="top" width="50%" src="https://raw.githubusercontent.com/vkardin/vkardin/main/assets/readme/tile-koly-ru.svg" alt="Коли Є: Когда выключат и когда включат свет"></a><a href="https://vkardin.github.io/porih/ru/"><img align="top" width="50%" src="https://raw.githubusercontent.com/vkardin/vkardin/main/assets/readme/tile-porih-ru.svg" alt="Поріг: Маршрут курьера до самой двери, с кодом домофона"></a><a href="https://vkardin.github.io/blackoutmode/ru/"><img align="top" width="50%" src="https://raw.githubusercontent.com/vkardin/vkardin/main/assets/readme/tile-blackoutmode-ru.svg" alt="BlackoutMode: Ноутбук доживает до конца отключения"></a><a href="https://vkardin.github.io/tukk/ru/"><img align="top" width="50%" src="https://raw.githubusercontent.com/vkardin/vkardin/main/assets/readme/tile-tukk-ru.svg" alt="Tukk: Встряхнул телефон, загорелся фонарик"></a><a href="https://vkardin.github.io/klokko/ru/"><img align="top" width="50%" src="https://raw.githubusercontent.com/vkardin/vkardin/main/assets/readme/tile-klokko-ru.svg" alt="Klokko: Спокойные часы, пока телефон заряжается"></a><a href="https://vkardin.github.io/uni-homebot/ru/"><img align="top" width="50%" src="https://raw.githubusercontent.com/vkardin/vkardin/main/assets/readme/tile-uni-homebot-ru.svg" alt="UNI: Домашний сервер отвечает в Telegram"></a></p>

<p align="center"><a href="https://vkardin.github.io/ru/">Все программы</a> · <a href="https://github.com/vkardin">github.com/vkardin</a></p>
<!-- project-family:end -->
