# Perfora

Загрузчик фильмов, сериалов и видео для Windows: Rezka целыми сезонами, YouTube, VK и сотни других сайтов, онлайн-кинотеатры через перехват потока. Библиотека с обложками, история загрузок, подписки на новые серии, конвертер.

## Установка

Готовый установщик лежит в ветке [`builds`](../../tree/builds): `Perfora-<версия>-setup.exe`. Переносная версия — `Perfora-<версия>-win64.zip`.

Каждый пуш в `main` собирается заново.

## Из исходников

```
py -m pip install PySide6 yt-dlp playwright HdRezkaApi beautifulsoup4 imageio-ffmpeg requests
py Perfora.pyw
```

Локальная сборка: `build_exe.bat`.

Что изменилось в версиях — в [ИЗМЕНЕНИЯ.md](ИЗМЕНЕНИЯ.md).
