# Текущее состояние разработки

## Проверки

```sh
.venv/bin/python -m unittest discover -s tests -v
sh tools/build_vision.sh
.venv/bin/python tools/inspect_frame.py tests/fixtures/call-frame.png
.venv/bin/python -m poker_engine.simulate --hands 100 --players 3 --version 2 --opponent loose
```

Распознавание использует macOS Vision, ADB и образцы для экрана 360 × 800. На других конфигурациях потребуются изменения.

## Наблюдение

```sh
.venv/bin/python tools/run_control.py --seconds 30 --max-actions 3
```

По умолчанию контроллер работает без нажатий. Он оценивает число соперников по видимым рубашкам. Параметр `--opponents` задаёт число вручную для диагностики.

Экспериментальный режим с нажатиями включается флагом `--execute`. Лимит `--call-budget` ограничивает суммарную стоимость коллов, а `--max-actions` ограничивает число решений. Эти лимиты не измеряют фактический убыток или баланс. `--launch` запускает поиск стола.

## Ограничения

Контроллер поддерживает распознанные пас, чек и колл. Рейзы в интерфейсе пока не выполняются. Распознавание рангов и количества соперников экспериментальное. Пилотный запуск не обработал ни одного решения. Статистика реальных раздач и баланс ещё не собираются. Положительный винрейт в приложении не подтверждён.

Поиск стола сначала использует Create. Если открывается режим зрителя, скрипт ищет свободное место или подходящий стол в Opened. При отсутствии подходящего места он останавливается.

## Дополнительные инструменты

`tools/audit_frames.py` показывает причины отклонения кадров. Параметр `--min-stack` задаёт нижнюю границу видимого стека перед действием.

Симулятор принимает `--ledger runs/unique-name.jsonl`. Результаты можно свести через `tools/ledger_report.py` и сравнить через `tools/compare_ledgers.py`. Для парного сравнения нужны одинаковые seed и условия.

Стратегии v3 и v4 экспериментальные. Контроллер использует v2. Учёт завершённых раздач приложения ещё не подключён.

## Окно рейза

`poker_engine/raise_panel.py` содержит экспериментальный драйвер откалиброванного окна. Без подтверждённого профиля окна он не подключён к контроллеру. Стратегия v4 проверена на независимых симуляциях с неоднозначным результатом. См. журнал и файлы `runs/holdout-*`.

## Состояние сессии и границы

```sh
.venv/bin/python -m poker_engine.session runs/local-session --hands 100 --version 4 --opponent loose
```

Повтор команды продолжает локальную симуляцию с теми же параметрами. Результаты пишутся в `hands.jsonl`, состояние незавершённой раздачи — в `open-hand.json`.

`--track-dir`, `--hero-name` и `--big-blind-cents` включают экспериментальный учёт по видимым границам раздач. Контроллер принимает только раздачи между двумя устойчивыми экранами ожидания. При пропуске границы, смене карт или длительном разрыве запись отбрасывается. Пополнения во время наблюдения нужно учитывать отдельно через `HandTracker.adjust`. Автоматическое обнаружение пополнений отсутствует. На реальных последовательностях завершение раздачи ещё не подтверждено.

Для экспериментального рейза контроллер принимает `--raise-profile` и `--raise-budget` при `--execute`. Профиль должен содержать проверенные на реальном интерфейсе поля `panel`, `open_point`, `minimum_box`, `maximum_box`, `hero_bet_box`. Поля панели описаны в `PanelProfile`. Суммы должны обозначать общий размер ставки на текущей улице, а `hero_bet_box` — уже внесённую на этой улице сумму. Если таких полей в интерфейсе нет, этот профиль не подходит. Перед использованием проверьте снимок через `tools/check_raise_profile.py`. Готового профиля реального окна пока нет.

## Стратегия v5 и журнал

V5 доступна в локальном симуляторе через `--version 5`. Диапазоны оцениваются по предыдущим действиям соперников в раздаче. Сравнение со стратегией v2 со сменой мест выполняет `tools/duel.py`. Результаты сохранены в `runs/duel-*`.

`tools/inspect_history.py` разбирает сохранённый снимок окна истории. Координаты области можно задать через `--box`. Распознавание имён и улиц требует проверки на последовательности кадров. В контроллер этот источник пока не подключён.

Интеграционный тест `.venv/bin/python tests/control_replay.py` проверяет весь путь рейза через синтетический ADB и окно. Он не подтверждает совместимость с реальным окном приложения.

## Частота опроса и задержка действий

Снимки ADB поступают в отдельном потоке с целевым периодом 200 мс. Контроллер проверяет два последних кадра и сверяет новый кадр перед Check, Call или Fold. В сводке записываются число кадров, максимальный интервал и число интервалов дольше секунды. Поле `elapsed_ms` в журнале решения измеряет время от получения первого кадра обработанной пары до отправки команды.

`--expected-blinds 0.50/1` включает проверку блайндов по заголовку. При запуске через `--launch` она включается автоматически. В пилоте до ускорения приложение приняло один Call за 3.61 с. На новой версии измерен максимальный интервал захвата 273 мс за 12 секунд на Pixel 8. Воспроизведение Check, Call и Fold на реальных сохранённых кадрах через поддельный ADB заняло 0.95–1.47 с на действие. Время в живой игре после ускорения предстоит измерить. Все 50 тестов прошли.

## Живой замер действий

Контроллер на столе 0.50/1 выполнил три Check, два Call и один Fold. Все шесть действий подтверждены по реакции приложения. Пять нажатий отправлены в пределах 1.42 с после появления кнопок. Первый Check потребовал добавления образца карты во время хода и занял около 11 с. Максимальный интервал кадров составил 365 мс за 180 секунд. Подробности и кадры указаны в WORK_LOG.md.


## Live strategy adaptation

Live Pilot now learns only from public opponent state transitions: mode 3/4/5/6 are interpreted as fold/check/call/raise. A model updates only when a status changes, is keyed by seat, and resets when that seat's player ID changes. Active opponents' estimated ranges are passed into strategy v2.

Position is inferred only after both 0.50/1 blinds are observed at the start of a hand and their seats are adjacent in the five-seat table. The button is inferred from the small-blind seat; if evidence is incomplete, position remains unknown and the strategy uses a neutral middle position. Clockwise seat numbering is an assumption to verify against a live hand.

Continuation bets remain disabled because the stream does not yet expose a verified preflop-aggressor marker. Raise sizing remains Min because a larger-size panel profile has not been validated. Tests for position inference and public-action adaptation were added but still need to be run in the local virtual environment.


## UI render guard (2026-12-21)

После получения серверного события очереди герой ждёт 500 мс перед чтением и нажатием UI-кнопки. Во время ожидания продолжается чтение сетевого потока; если очередь, состояние стола или свежесть данных изменились, действие отменяется. Для открытия окна рейза тот же интервал применяется повторно после открытия панели. Добавлены unit-тесты ожидания и немедленной отмены при смене состояния. Живой прогон после изменения ещё не выполнялся.


## Диагностика тестов и консольный лог (2026-12-21)

- Исправлено определение кнопки дилера: пары блайндов распознаются до первой улицы/действия, а вывод позиции повторно проверяется при первом mode-событии. Для пяти мест требуется соседство SB и BB; иначе позиция остаётся неизвестной.
- Учёт действий соперника теперь ведёт собственную карту последнего наблюдавшегося mode и не считает повторный снимок вторым действием. Первый статус без известного предыдущего статуса используется только как базовая точка, а не как действие.
- `tools/run_tcp.py` теперь печатает краткие DECISION / TAP / CONFIRMED / SKIP / SUMMARY строки, но продолжает писать все исходные поля JSON в JSONL.
- Добавлен `bash tools/run_poker.sh`: одна команда запускает live/execute и создаёт `runs/pilot-<timestamp>.jsonl`. Параметры настраиваются переменными окружения.
- Добавлены тесты для краткого лога. Изменения опубликованы, но тестовый набор в локальном окружении пользователя ещё не запускался; требуется прогон перед живой сессией.


## Adaptive equity refinement (2026-12-21)

- Live strategy v2 now performs a second independent Monte Carlo batch only when the first equity estimate is within 2.5 percentage points of a call or raise decision boundary.
- The second batch uses at least 300 additional trials (or twice the configured base trial count) and combines both batches by trial count. Clear decisions retain the previous fast path.
- Postflop value-raise estimates against the narrower calling range use the same refinement rule.
- Added a unit test proving a borderline call estimate is refined and the combined estimate changes the decision. This is a variance-reduction safeguard, not proof of stronger win rate; live latency and held-out simulation results still need measurement.


## Free-play opponent prior (2026-12-21)

- Strategy v2 now starts unknown opponents with a wide 72% preflop range instead of treating them as relatively selective.
- A public raise maps to a wide range (about 84% for the first observed raise); repeated raises widen further, capped at 98%. Calls also retain a wide range.
- Estimates are street-specific and still use only public actions. This encodes the low chip-cost / high aggression environment without assuming every shove is random.
- This is an explicit exploitable-pool hypothesis, not a measured win-rate improvement. Validate with matched-seed holdout simulations and live hand logs before tightening or widening further.


## Aggressive free-play opponent model refinement

- Replaced the simple raise-count heuristic with a Beta-smoothed, street-specific raise-frequency estimate (Beta(3,5) prior).
- Unknown opponents retain the loose 72% prior. A single observed raise widens the estimate, repeated raises widen it further, and mixed calls/folds/checks moderate the estimate instead of treating every historical raise as a permanent aggression label.
- Call-heavy streets use a separate wide-call estimate; observations on one street do not contaminate another street's range.
- Added tests for mixed actions and street isolation. These changes improve the model's calibration logic, but no win-rate claim is made until the full suite and matched-seed holdout simulations are run.


## Open-lobby player churn

- Opponent reads are session-local to the current player occupying a seat. When a public player event changes or vacates that seat's player ID, both the learned range model and its last-mode baseline are cleared.
- This prevents a newcomer inheriting the previous occupant's aggression/bluff profile and prevents the first mode snapshot for the newcomer being miscounted as a raise/call transition.
- Models still persist across hands while the same player remains seated, allowing useful reads to accumulate without tournament-style assumptions about a stable field.
- Added a regression test for replacing a player in an occupied seat. No win-rate claim until full tests and open-lobby holdout runs are measured.


## Recent-style adaptation for open-lobby opponents

- Opponent range estimates now use a bounded rolling window of the last 20 observed actions per street rather than lifetime counts.
- This lets the model cool down a historical aggression read when a regular starts calling/checking more, and ramp it up when recent raises increase.
- The window is separate per street and remains keyed to the current player occupying the seat; player replacement still resets the entire model.
- Added tests for style-change adaptation and bounded history. This is a more responsive heuristic, not a measured win-rate claim; compare on matched-seed, multi-opponent holdouts and inspect calibration before tuning the window size.


## Free-play aggression tuning

- Lowered preflop open thresholds (especially late position) and reduced the extra penalty for multiple opponents.
- Reduced the call-equity cushion to a small fixed low-risk premium with a modest multiway adjustment, making the bot less likely to over-fold when loose players shove.
- Lowered postflop value-raise thresholds modestly. Equity is still calculated against the observed wide opponent ranges; this does not mean calling every shove.
- Added tests for marginal button opens and a marginally priced call against a wide range. Full test suite and statistically meaningful win-rate evaluation still need to be run locally/on holdout simulations.


## Pilot log review and aggression follow-up (2026-12-21)

- Reviewed four uploaded pilot JSONL runs. In the 3 runs with decisions, the combined sample showed many folds/checks/calls and zero raises; several hands were short-stacked multiway or faced substantial call prices, so not every fold was a strategy error.
- The actionable leak was the very high preflop open-raise equity threshold in limped pots. Lowered it materially (position-adjusted 0.35–0.43 baseline plus a small multiway penalty) and modestly lowered facing-action and postflop value-raise thresholds. This should create more value raises when checked to, without forcing raises with arbitrary weak hands.
- Fixed a model implementation mismatch: the opponent model maintained a rolling recent-action window but calculated ranges from lifetime counters. Range estimates now actually use the recent window, so old aggression fades as intended.
- Added a regression test for a marginal multiway limped-pot raise. No measured win-rate claim: full unit tests and matched-seed holdout simulations must run before judging whether this is profitable.
- Logs also show UI readiness failures and one unknown_stack_or_all_in skip, plus an unknown_event parser reset in an older run. These are execution/state-ingestion issues, not reasons to loosen poker thresholds; capture the detailed raw event name/schema before adding parser support.
