# MP3 Downloader Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Windows-приложение с окном и треем: ссылка YouTube/Spotify → MP3 320 kbps с тегами и обложкой; автодетект буфера обмена с переключателем.

**Architecture:** Пакет `mp3dl` (src-layout). Чистое ядро без Qt: разбор ссылок → получение списка треков (`Collection` из `TrackMeta`) → для Spotify подбор видео на YouTube Music → загрузка yt-dlp + ffmpeg → теги mutagen. Поверх ядра — Qt-слой: менеджер очереди в пуле потоков с сигналами, главное окно, трей, наблюдатель буфера.

**Tech Stack:** Python 3.13 (venv через uv), PySide6, yt-dlp, ytmusicapi, mutagen, requests, ffmpeg (winget `Gyan.FFmpeg`), pytest.

**Spec:** `docs/superpowers/specs/2026-12-01-mp3-downloader-design.md`

## Global Constraints

- Только Windows 11; Python 3.13 (не 3.15 — нет колёс PySide6).
- MP3 320 kbps (`preferredquality: "320"`), ID3v2.3 теги: TIT2, TPE1, TALB, TRCK, TDRC, APIC.
- Папка по умолчанию: `%USERPROFILE%\Music\MP3 Downloads`; коллекции — в подпапке с именем плейлиста/альбома.
- Данные приложения: `%APPDATA%\MP3Downloader\` (`settings.json`, `history.json`, `app.log`).
- Имя файла: `Исполнитель - Название.mp3` (несколько исполнителей через `, `), запрещённые символы Windows заменяются, длина ≤ 150.
- Параллельно 3 загрузки.
- Автодетект: переключатель в окне и в меню трея, синхронизированы, сохраняется в `settings.json` (`autodetect: bool`, по умолчанию `true`).
- Обновление yt-dlp не чаще раза в сутки, в фоне, не блокирует запуск.
- Интерфейс на русском.

## Review Focus

- Одна и та же ссылка скопирована дважды (или буфер меняется на тот же текст) → не ставить в очередь повторно, пока она в очереди/уже скачана в этой сессии. Тест в Task 6 (`test_watcher_dedup`).
- Ссылка с мусором (`?si=...`, `&list=...&index=3`, `music.youtube.com`, `youtu.be`, `shorts`, `intl-ru` в Spotify) → корректно распознаётся. Тесты в Task 2.
- Spotify-трек без хорошего совпадения на YouTube (разница длительности > 7 с у всех кандидатов) → статус «Не найдено», а не скачивание случайного видео. Тест в Task 4 (`test_pick_best_rejects_far_duration`).
- Нет интернета / видео недоступно / возрастное ограничение → ошибка только у этого трека, очередь идёт дальше, есть «Повторить». Тест в Task 6 (`test_manager_isolates_failures`).
- Имя трека с `/ \ : * ? " < > |` или очень длинное → валидное имя файла. Тест в Task 1 (`test_safe_filename_*`).

---

### Task 1: Окружение, каркас, модели, имена файлов, настройки

**Files:**
- Create: `pyproject.toml`, `.gitignore`, `src/mp3dl/__init__.py`, `src/mp3dl/models.py`, `src/mp3dl/naming.py`, `src/mp3dl/settings.py`
- Test: `tests/test_naming.py`, `tests/test_settings.py`

**Interfaces:**
- Produces:
  - `@dataclass TrackMeta(title: str, artists: list[str], album: str = "", track_no: int | None = None, year: str = "", duration_s: float | None = None, cover_url: str = "", youtube_url: str = "", key: str = "")` — `key` уникальный ключ (`yt:<id>` / `sp:<id>`); свойство `artist_str -> str` (`", ".join(artists)`).
  - `@dataclass Collection(name: str, tracks: list[TrackMeta], is_single: bool)`.
  - `naming.safe_filename(meta: TrackMeta) -> str` (с `.mp3`), `naming.safe_dirname(name: str) -> str`.
  - `settings.Settings(output_dir: str, autodetect: bool = True, autostart: bool = False, minimize_to_tray: bool = True, last_ytdlp_update: str = "")`, `Settings.load(path: Path | None = None) -> Settings`, `Settings.save(path=None)`.
  - `settings.History(path=None)`: `contains(key) -> bool`, `add(key, file_path: str)`, потокобезопасно, сохраняет сразу.
  - `settings.app_dir() -> Path` (создаёт `%APPDATA%\MP3Downloader`).

- [ ] **Step 1:** Установить: `winget install astral-sh.uv`, `winget install Gyan.FFmpeg`; `git init`; `uv venv --python 3.13 --seed .venv`; `uv pip install -e .[dev]` (deps: PySide6, yt-dlp, ytmusicapi, mutagen, requests; dev: pytest). Проверка: `.venv\Scripts\python -c "import PySide6, yt_dlp, ytmusicapi, mutagen"` без ошибок.
- [ ] **Step 2: Тесты**
  - `test_safe_filename_basic`: `TrackMeta("Song", ["A","B"])` → `"A, B - Song.mp3"`.
  - `test_safe_filename_illegal_chars`: title `'a/b:c*?"<>|'` → в результате нет ни одного из `\/:*?"<>|`.
  - `test_safe_filename_long`: title из 400 символов → `len(result) <= 150` и оканчивается на `.mp3`.
  - `test_safe_filename_trailing_dot_space`: `"Song. "` → имя без точки/пробела перед `.mp3`.
  - `test_settings_roundtrip(tmp_path)`: изменить `autodetect=False`, save, load → `False`; отсутствующий файл → значения по умолчанию.
  - `test_history_roundtrip(tmp_path)`: `add("yt:x","f.mp3")` → новый `History` из того же файла `contains("yt:x")`.
- [ ] **Step 3:** Запустить `pytest tests -q` → FAIL. Реализовать. → PASS.
- [ ] **Step 4:** Commit `feat: project skeleton, models, naming, settings`.

### Task 2: Разбор ссылок

**Files:** Create `src/mp3dl/links.py`; Test `tests/test_links.py`

**Interfaces:**
- Produces: `LinkKind = Literal["yt_video","yt_playlist","sp_track","sp_album","sp_playlist"]`; `@dataclass Link(kind: LinkKind, id: str, url: str)` где `url` — нормализованный; `classify(url: str) -> Link | None`; `extract_links(text: str) -> list[Link]` (все поддерживаемые ссылки из произвольного текста, без дублей, по порядку).

- [ ] **Step 1: Тесты** (параметризованные):
  - `https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=PLx&index=3` → `yt_video`, id `dQw4w9WgXcQ` (видео из плейлиста — одно видео).
  - `https://youtu.be/dQw4w9WgXcQ?si=abc`, `https://youtube.com/shorts/dQw4w9WgXcQ`, `https://music.youtube.com/watch?v=dQw4w9WgXcQ` → `yt_video`.
  - `https://www.youtube.com/playlist?list=PLabc` и `https://music.youtube.com/playlist?list=OLAK5uy_x` → `yt_playlist`.
  - `https://open.spotify.com/track/4uLU6hMCjMI75M1A2tKUQC?si=x`, `https://open.spotify.com/intl-ru/track/4uLU6...` → `sp_track`; `/album/<id>` → `sp_album`; `/playlist/<id>` → `sp_playlist`; `spotify:track:<id>` → `sp_track`.
  - `https://example.com`, `hello`, `https://open.spotify.com/artist/x` → `None`.
  - `extract_links("смотри https://youtu.be/dQw4w9WgXcQ и https://youtu.be/dQw4w9WgXcQ")` → 1 элемент.
- [ ] **Step 2:** FAIL → реализовать (urllib.parse + regex) → PASS.
- [ ] **Step 3:** Commit `feat: link parsing`.

### Task 3: Метаданные Spotify и YouTube

**Files:** Create `src/mp3dl/spotify.py`, `src/mp3dl/youtube.py`; Test `tests/test_spotify.py`, `tests/test_youtube.py`, fixtures `tests/fixtures/sp_track.html`, `tests/fixtures/sp_playlist.html` (сохранить реальные embed-страницы).

**Interfaces:**
- Consumes: `Link`, `TrackMeta`, `Collection`.
- Produces:
  - `spotify.parse_embed(html: str) -> Collection` — из `<script id="__NEXT_DATA__">` → `props.pageProps.state.data.entity`. Трек: `title`, `artists[].name`, `duration` (мс → с), `releaseDate.isoString[:4]`, обложка — самое большое изображение из `visualIdentity.image` / `coverArt.sources`. Список: `trackList[]` (`title`, `subtitle` → artists, разделитель `,` с NBSP, `duration`, `uri`). Для альбома `album = entity.name`, `track_no = индекс+1`; для альбома и одиночного трека — обложка сущности.
  - `spotify.fetch(link: Link) -> Collection` — GET `https://open.spotify.com/embed/{type}/{id}` с браузерным User-Agent, затем `parse_embed`. Для треков плейлиста без обложки — дозагрузка embed каждого трека лениво делается в загрузчике (`spotify.enrich(meta) -> TrackMeta`, добавляет cover_url/year).
  - `youtube.clean_title(s: str) -> str` — убрать `(Official Video)`, `[Official Music Video]`, `(Lyrics)`, `(Audio)`, `(HD)`, `| ...` хвосты и т.п.
  - `youtube.meta_from_info(info: dict) -> TrackMeta` — если есть `track`/`artist(s)` (YouTube Music) — использовать их и `album`; иначе разбор `"Исполнитель - Название"` из title, иначе artist = `uploader` без ` - Topic`. `cover_url` = `thumbnail` (максимальный), `key = "yt:" + id`, `youtube_url`.
  - `youtube.fetch(link: Link) -> Collection` — yt-dlp `extract_info(download=False)`; для плейлиста `extract_flat="in_playlist"` (быстро), метаданные каждого трека уточняются при загрузке.
- [ ] **Step 1: Тесты**
  - `test_parse_embed_track`: fixture → 1 трек, title `"Never Gonna Give You Up"`, artists `["Rick Astley"]`, `210 < duration_s < 216`, `cover_url` начинается с `https://`.
  - `test_parse_embed_playlist`: fixture → `len(tracks) == 50`, у каждого непустые title/artists/key, artists не содержат NBSP.
  - `test_clean_title`: `"Rick Astley - Never Gonna Give You Up (Official Music Video)"` → `"Rick Astley - Never Gonna Give You Up"`.
  - `test_meta_from_info_music`: `{"id":"x","title":"t","track":"Song","artists":["A"],"album":"Al"}` → title `Song`, artists `["A"]`, album `Al`.
  - `test_meta_from_info_plain`: title `"Artist - Song (Official Video)"`, uploader `"Chan"` → artists `["Artist"]`, title `"Song"`.
  - `test_meta_from_info_topic`: title `"Song"`, uploader `"Artist - Topic"` → artists `["Artist"]`.
- [ ] **Step 2:** FAIL → реализовать → PASS.
- [ ] **Step 3:** Ручная проверка сетью: `python -c` с `spotify.fetch` на альбом и `youtube.fetch` на плейлист — списки не пустые. Проверить большой Spotify-плейлист (>100 треков): если embed отдаёт не всё — в `Collection` поле не добавлять, но логировать предупреждение и показывать его в UI (статус коллекции «Spotify отдал N треков»).
- [ ] **Step 4:** Commit `feat: spotify and youtube metadata`.

### Task 4: Подбор видео для Spotify-трека

**Files:** Create `src/mp3dl/matcher.py`; Test `tests/test_matcher.py`

**Interfaces:**
- Produces: `@dataclass Candidate(video_id: str, title: str, artists: list[str], duration_s: float | None, album: str, is_song: bool)`; `score(meta: TrackMeta, c: Candidate) -> float` (0..1); `pick_best(meta, cands: list[Candidate]) -> Candidate | None`; `find_on_youtube(meta: TrackMeta) -> Candidate | None` (ytmusicapi `search(q, filter="songs")`, при пустом/плохом — `filter="videos"`; запрос `f"{artist_str} {title}"`).
- Правила: отвергнуть кандидата, если `|Δдлительность| > 7` с (если обе известны); штраф за слова `live, remix, cover, karaoke, instrumental, sped up, slowed, 8d, nightcore`, если их нет в исходном названии; совпадение названия — нормализованное сходство (difflib), исполнителя — пересечение множеств; `is_song` +бонус. Порог принятия `0.55`.
- [ ] **Step 1: Тесты**
  - `test_pick_best_prefers_exact`: точное совпадение (Δ1 c, song) побеждает `"... (Live)"` с Δ0.
  - `test_pick_best_rejects_far_duration`: единственный кандидат с Δ30 с → `None`.
  - `test_pick_best_allows_remix_if_requested`: исходный title содержит `Remix` → кандидат с Remix принимается.
  - `test_pick_best_empty` → `None`.
- [ ] **Step 2:** FAIL → реализовать → PASS.
- [ ] **Step 3:** Commit `feat: youtube matcher for spotify tracks`.

### Task 5: Загрузка и теги

**Files:** Create `src/mp3dl/tagger.py`, `src/mp3dl/downloader.py`, `src/mp3dl/updater.py`; Test `tests/test_tagger.py`, `tests/test_downloader.py`

**Interfaces:**
- Consumes: `TrackMeta`, `safe_filename`, `find_on_youtube`, `spotify.enrich`, `youtube.meta_from_info`.
- Produces:
  - `tagger.write_tags(path: Path, meta: TrackMeta, cover: bytes | None) -> None` (ID3v2.3, обложка — JPEG; webp-миниатюры YouTube конвертировать в JPEG через Pillow или QImage — выбрать Pillow, добавить в deps; YouTube-миниатюры 16:9 обрезать по центру до квадрата).
  - `downloader.find_ffmpeg() -> str` — `shutil.which("ffmpeg")`, иначе поиск в `%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg*\**\bin\ffmpeg.exe`; иначе `RuntimeError("ffmpeg не найден")`.
  - `class DownloadError(Exception)`; `class NotFoundError(DownloadError)`.
  - `downloader.process(meta: TrackMeta, out_dir: Path, progress: Callable[[float, str], None], cancel: threading.Event) -> Path` — для Spotify: `enrich` → `find_on_youtube` (нет → `NotFoundError`) → `youtube_url`, album из кандидата если пуст; для YouTube: уточнить `meta_from_info` из полного info. Загрузка yt-dlp: `format="bestaudio/best"`, `FFmpegExtractAudio mp3 320`, во временное имя, затем переименование в `safe_filename`; если файл уже существует — вернуть его без загрузки. progress(доля 0..1, текст статуса). Отмена — исключение из progress hook.
  - `updater.maybe_update(settings: Settings) -> bool` — если `last_ytdlp_update` не сегодня: `sys.executable -m pip install -U yt-dlp` (тихо, timeout 120 с), записать дату.
- [ ] **Step 1: Тесты**
  - `test_write_tags(tmp_path)`: сгенерировать 1 с тишины ffmpeg'ом в mp3, `write_tags` с title/artists/album/track_no/year и обложкой 10×10 JPEG → mutagen читает TIT2/TPE1/TALB/TRCK/TDRC и один APIC.
  - `test_cover_square`: изображение 160×90 → JPEG квадратный 90×90.
  - `test_find_ffmpeg` → путь существует.
  - `test_process_youtube_live` (маркер `network`, пропускается без `--network`): короткое видео `https://www.youtube.com/watch?v=jNQXAC9IVRw` → mp3 существует, bitrate 320000, есть TIT2.
- [ ] **Step 2:** FAIL → реализовать → PASS (включая `pytest -m network --network`).
- [ ] **Step 3:** Commit `feat: downloader, tagger, yt-dlp updater`.

### Task 6: Менеджер очереди и наблюдатель буфера (Qt, без окна)

**Files:** Create `src/mp3dl/manager.py`, `src/mp3dl/clipboard.py`; Test `tests/test_manager.py`, `tests/test_clipboard.py` (pytest-qt в dev deps)

**Interfaces:**
- Consumes: `extract_links`, `spotify.fetch`, `youtube.fetch`, `downloader.process`, `History`, `Settings`.
- Produces:
  - `@dataclass Job(id: int, meta: TrackMeta, out_dir: Path, status: Literal["queued","searching","downloading","converting","done","skipped","not_found","error","cancelled"], progress: float, message: str, path: Path | None, group: str)`.
  - `class DownloadManager(QObject)`: сигналы `job_added(Job)`, `job_updated(Job)`, `collection_resolving(str url)`, `collection_resolved(str url, str name, int count)`, `collection_failed(str url, str error)`; методы `submit_url(url: str) -> bool` (False, если ссылка уже обрабатывается/была отправлена в этой сессии), `retry(job_id)`, `cancel(job_id)`, `cancel_all()`, `clear_finished()`. Разрешение коллекции и загрузки — в `QThreadPool` (макс. 3 загрузки), сигналы в GUI-поток. Трек из `History` — статус `skipped`, если файл ещё существует. Для коллекций с `is_single=False` out_dir = `output_dir / safe_dirname(name)`.
  - `class ClipboardWatcher(QObject)`: `__init__(clipboard: QClipboard)`, свойство `enabled` (setter), сигнал `link_detected(str url)`; реагирует на `dataChanged`, излучает только новые ссылки (не излучать текст, который уже был в буфере при включении; дедупликация по нормализованному url за сессию).
- [ ] **Step 1: Тесты**
  - `test_watcher_dedup(qtbot)`: включён; установить в буфер ссылку дважды и тот же текст ещё раз → 1 сигнал.
  - `test_watcher_disabled(qtbot)`: `enabled=False` → 0 сигналов; включить → ссылка, уже лежащая в буфере, не излучается; новая — излучается.
  - `test_watcher_ignores_non_links(qtbot)`: `"привет"` → 0 сигналов.
  - `test_manager_isolates_failures(qtbot, monkeypatch)`: подменить `fetch` на коллекцию из 3 треков, `process` падает на втором → статусы `done, error, done`.
  - `test_manager_submit_duplicate`: повторный `submit_url` той же ссылки → `False`.
- [ ] **Step 2:** FAIL → реализовать → PASS.
- [ ] **Step 3:** Commit `feat: download manager and clipboard watcher`.

### Task 7: Окно, трей, запуск

**Files:** Create `src/mp3dl/ui/main_window.py`, `src/mp3dl/ui/job_widget.py`, `src/mp3dl/ui/settings_dialog.py`, `src/mp3dl/ui/tray.py`, `src/mp3dl/ui/icon.py`, `src/mp3dl/autostart.py`, `src/mp3dl/__main__.py`, `scripts/make_shortcut.ps1`

**Interfaces:**
- Consumes: `DownloadManager`, `ClipboardWatcher`, `Settings`, `updater.maybe_update`.
- Produces: `python -m mp3dl` запускает приложение; одиночный экземпляр (`QLocalServer` с именем `MP3Downloader`; второй запуск показывает окно первого и выходит).
- Окно: сверху поле ввода + кнопка «Скачать» (Enter тоже); переключатель «Ловить скопированные ссылки»; список задач (обложка-миниатюра, «Исполнитель — Название», статус-текст, прогресс-бар, кнопки ↻ Повторить / ✕ Отмена / 📂 показать файл); низ: «Открыть папку», «Очистить готовые», «Настройки», счётчик. Тема следует системной (Fusion + палитра).
- Трей: значок, клик — показать окно; меню: «Показать», чекбокс «Ловить скопированные ссылки» (синхронно с окном), «Открыть папку», «Выход». Закрытие окна — в трей, если `minimize_to_tray`. Уведомление трея при автодетекте («Добавлено: …») и по завершении коллекции.
- Настройки: папка (выбор), автозапуск с Windows (`HKCU\...\Run` через `winreg`, `autostart.set_enabled(bool)`), сворачивать в трей.
- Иконка: рисуется QPainter в `icon.py`, сохраняется в `%APPDATA%\MP3Downloader\app.ico` для ярлыка.
- `scripts/make_shortcut.ps1`: ярлык «MP3 Downloader» на рабочем столе → `.venv\Scripts\pythonw.exe -m mp3dl`, рабочая папка — проект, иконка `app.ico`.
- [ ] **Step 1:** Реализовать. Запустить `python -m mp3dl`, проверить (computer-use/скриншоты): ввод ссылки YouTube → трек скачан с обложкой; Spotify-трек → правильная песня; Spotify-альбом → подпапка, номера треков; переключатель в окне и трее синхронны и переживают перезапуск; копирование ссылки при включённом автодетекте → задача появляется, при выключенном — нет; второй запуск поднимает первое окно.
- [ ] **Step 2:** Запустить `scripts/make_shortcut.ps1`, ярлык работает.
- [ ] **Step 3:** Полный `pytest -q` → PASS. Commit `feat: main window, tray, shortcut`.
