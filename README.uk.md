<!-- header:start -->
<p align="center"><img src=".github/assets/banner-uk.png" alt="Perfora: Фільми, серіали й відео у вас на комп’ютері" width="100%"></p>

<p align="center">
<a href="https://github.com/vkardin/perfora/tree/builds"><img src="https://raw.githubusercontent.com/vkardin/vkardin/main/assets/readme/button-perfora-download-uk.svg" height="46" alt="Завантажити"></a>
</p>

<p align="center">Windows 10 і 11 · безкоштовно<br>
<a href="README.md">English</a> · <a href="README.ru.md">Русский</a> · <b>Українська</b></p>
<!-- header:end -->

**Perfora** завантажує фільми, серіали та відео на комп’ютер з Windows: цілими сезонами, з вибором озвучення та якості. Інтерфейс російською.

## Встановлення

Готовий інсталятор лежить у гілці [`builds`](https://github.com/vkardin/perfora/tree/builds): `Perfora-<версія>-setup.exe`. Портативна версія: `Perfora-<версія>-win64.zip`.

Кожен пуш у `main` збирається заново.

## Що вміє

- **Онлайн-кінотеатри:** будь-який сайт із плеєром HDVB, Tortuga, Ashdi та іншими на Playerjs. Сезон, серії та озвучення на вибір, без реклами.
- **Rezka** цілими сезонами з вибором озвучення та якості.
- **YouTube, VK, Twitch** і сотні інших сайтів через yt-dlp.
- Бібліотека з обкладинками, історія завантажень, підписки на нові серії та сезони, конвертер.

## Збирання

```
py -m pip install PySide6 yt-dlp playwright HdRezkaApi beautifulsoup4 imageio-ffmpeg requests
py Perfora.pyw
```

Локальна збірка: `build_exe.bat`.

Що змінилося у версіях, написано в [ИЗМЕНЕНИЯ.md](ИЗМЕНЕНИЯ.md) (російською).

## Зворотний зв’язок і підтримка

- Помилки та ідеї: [GitHub Issues](https://github.com/vkardin/perfora/issues)

<!-- project-family:start -->
## Інші програми

<p><a href="https://vkardin.github.io/video-glow/uk/"><img align="top" width="50%" src="https://raw.githubusercontent.com/vkardin/vkardin/main/assets/readme/tile-video-glow-uk.svg" alt="Video Glow: М’яке світло навколо відео в колір кадру"></a><a href="https://vkardin.github.io/leveler/uk/"><img align="top" width="50%" src="https://raw.githubusercontent.com/vkardin/vkardin/main/assets/readme/tile-leveler-uk.svg" alt="Leveler: Діалоги чути, вибухи не глушать"></a><a href="https://vkardin.github.io/snapt/uk/"><img align="top" width="50%" src="https://raw.githubusercontent.com/vkardin/vkardin/main/assets/readme/tile-snapt-uk.svg" alt="Snapt: Скриншот однією клавішею, стрілки одразу поверх"></a><a href="https://vkardin.github.io/video-drift/uk/"><img align="top" width="50%" src="https://raw.githubusercontent.com/vkardin/vkardin/main/assets/readme/tile-video-drift-uk.svg" alt="Video Drift: Відео у віконці поверх усього іншого"></a><a href="https://vkardin.github.io/koly/uk/"><img align="top" width="50%" src="https://raw.githubusercontent.com/vkardin/vkardin/main/assets/readme/tile-koly-uk.svg" alt="Коли Є: Коли вимкнуть і коли ввімкнуть світло"></a><a href="https://vkardin.github.io/porih/uk/"><img align="top" width="50%" src="https://raw.githubusercontent.com/vkardin/vkardin/main/assets/readme/tile-porih-uk.svg" alt="Поріг: Маршрут кур’єра до самих дверей, з кодом домофона"></a><a href="https://vkardin.github.io/blackoutmode/uk/"><img align="top" width="50%" src="https://raw.githubusercontent.com/vkardin/vkardin/main/assets/readme/tile-blackoutmode-uk.svg" alt="BlackoutMode: Ноутбук доживає до кінця відключення"></a><a href="https://vkardin.github.io/tukk/uk/"><img align="top" width="50%" src="https://raw.githubusercontent.com/vkardin/vkardin/main/assets/readme/tile-tukk-uk.svg" alt="Tukk: Струснув телефон, засвітився ліхтарик"></a><a href="https://vkardin.github.io/klokko/uk/"><img align="top" width="50%" src="https://raw.githubusercontent.com/vkardin/vkardin/main/assets/readme/tile-klokko-uk.svg" alt="Klokko: Спокійний годинник, поки телефон заряджається"></a><a href="https://vkardin.github.io/uni-homebot/uk/"><img align="top" width="50%" src="https://raw.githubusercontent.com/vkardin/vkardin/main/assets/readme/tile-uni-homebot-uk.svg" alt="UNI: Домашній сервер відповідає в Telegram"></a></p>

<p align="center"><a href="https://vkardin.github.io/uk/">Усі програми</a> · <a href="https://github.com/vkardin">github.com/vkardin</a></p>
<!-- project-family:end -->
