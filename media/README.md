# Конкурсный ролик

[Видео с русскими субтитрами](Praktika.mp4) · [Отдельные субтитры](Praktika.srt) · [Сценарий и текст диктора](story.tsv)

Монтаж по [репетиции](../docs/REHEARSAL.md) локальной сборки b552993. Страницы приложения отрисованы заново по сохранённой учебной сессии Лены. Для сравнения добавлен пример Саши. Ожидание запросов и набор текста пропущены. Голос синтезирован отдельно от приложения, используется [Piper Denis medium](https://huggingface.co/rhasspy/piper-voices/blob/main/ru/ru_RU/denis/medium/MODEL_CARD). Иллюстрация взята из frontend/index.html. Субтитры уже видны в кадре, отключите автоматическое подключение SRT при показе.

## Повторный монтаж

Рабочий каталог dist/studio исключён из Git. Для повторной сборки нужны Firefox, ImageMagick, librsvg, FFmpeg с libass и libx264, Noto Sans, отдельное окружение tts с piper-tts 1.9.2 и файлы ru_RU-denis-medium.onnx и .onnx.json под именами denis.onnx и denis.onnx.json. Команды выполняются из dist/studio. Перед запуском сохраните предыдущие результаты отдельно.

Для новых кадров нужна отдельная локальная копия приложения с единственной синтетической сессией по [сценарию Лены](../docs/JURY.md). Укажите её корень в BUILD. Используйте только проверенную учебную базу. Не включайте SQLite, промежуточные HTML, профиль браузера и модель голоса в репозиторий. Ответы API при повторной репетиции могут отличаться, проверьте соответствие текста и кадров.

```bash
PYTHONPATH="$BUILD" ../../.venv/bin/python ../../media/replay.py "$BUILD/data/sessions.sqlite" "$BUILD/frontend"
bash ../../media/render.sh
tts/bin/python ../../media/voice.py
python3 ../../media/film.py
ffprobe -v error -show_entries stream=codec_name,width,height,duration ../Praktika.mp4
ffmpeg -v error -xerror -i ../Praktika.mp4 -f null -
```

Если кадры и речь уже есть, достаточно шага film.py. Длительность и координаты рассчитаны на порядок сцен в story.tsv. Готовые файлы появляются в dist. После проверки перенесите MP4 и SRT вместе в media.
