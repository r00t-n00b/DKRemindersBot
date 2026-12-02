# DK Reminders Bot — Backlog

Актуальный источник правды по крупному backlog бота.

Сверено 02.12.2026 с production v414, коммит 27a3a5b.

Опубликовано:
- v401–v403 — управление алиасами, сортировка разделов и список напоминаний получателю;
- v404 — личная диагностика /debug_reminders и /history;
- v405–v408 — проверки получателя в голосовых, календарные даты с названием месяца, локальный разбор относительных интервалов с алиасом и следующей недели;
- v409–v410 — /unfinished, личный список, внешние списки по алиасу, кнопки завершения;
- v411 — компактное сообщение /unfinished и пустой экран.
- v412 — отключение превью ссылок в настройках, сортировка списка получателя по фактическому времени и повтор ввода алиаса после ошибки чтения базы.
- v413 — числа словами в существующих рекуррингах, локальный разбор календарных фраз в обычном тексте и тире-разделители.
- v414 — понятные правила повторения без обязательного дефиса; общий разбор команды и обычного текста.

Последний полный прогон локального кода — 1739 passed, 1 skipped (02.12.2026). Серверные проверки деплоев завершены. Для v413 проверены SHA256 кода, целостность/схема базы и разбор четырёх форматов на сервере; все 4531 записи из свежего бэкапа сохранены. Живая проверка пользователем отмечается только при явном подтверждении.

Опубликовано в v413 01.12.2026: расширен существующий разбор «каждый/каждые» — числа от одного до двенадцати словами, например «каждые две недели» и «каждые шесть месяцев». Числовые интервалы, «каждый месяц» и «каждый год» сохраняют прежнюю семантику. Прямой текст и /remind обрабатываются локально, поддержано тире-разделитель. 34 регрессионные проверки покрывают задачи обслуживания, выбор режима для интервалов, календарные серии без выбора режима, доставку и следующий повтор, пользовательское время, конец месяца и високосный год.

Опубликовано в v414 02.12.2026: понятные правила повторения принимаются без дефиса перед текстом; пример — `/remind каждый день в 09:30 дать витамин Д малому`. Общий разбор для /remind и обычного текста; сохранены календарное поведение, маршрутизация по алиасу/группе и bulk. 44 новых проверки, включая доставку, следующий повтор и дефисы внутри текста. Проверки после деплоя: код совпадает с коммитом, база целая, схема не изменена, все 4572 записи из свежего бэкапа сохранены, фраза со скриншота разобрана на сервере как daily 09:30.

Статусы:
- DONE — закрыто
- IN PROGRESS — начато, но не финализировано
- TODO — не начато / требует отдельной работы
- RULE — постоянное правило процесса

## 1. Delivery claim/status/retry — DONE

Production reminder-worker должен стабильно:
- claim-ить due reminders;
- не дублировать отправку;
- не терять reminders при ошибках;
- retry-ить failed delivery;
- корректно использовать статусы processing / sent / delivered / failed;
- переживать restart.

Связанные прод-проверки:
- команда проверки active/future/undelivered reminders в SQLite;
- проверка processing / sent / delivered состояний;
- восстановление после restart;
- понятный health-check или debug-команда для себя.

## 2. Time domain layer / timezone correctness — DONE

Закрыто:
- time domain layer;
- timezone correctness;
- timezone gate для plain text;
- сохранение CET как реального timezone, а не implicit default;
- продолжение исходного plain-text reminder после выбора timezone;
- смена timezone через /settings;
- напоминание про отпуск/переезд и смену timezone.

Остаётся проверить как часть voice UX:
- timezone gate для voice reminders, если пользователь новый.

## 3. Smart recurring / completion-based recurrence — DONE

Реализовано и покрыто автоматическими тестами:
- при создании интервальной серии бот предлагает «По расписанию» / «После выполнения» и отмену;
- до выбора серия и первое напоминание не создаются; выбор хранится в SQLite и переживает restart;
- календарные расписания и существующие серии сохраняют прежнее поведение;
- после Done следующее напоминание создаётся от фактического времени выполнения;
- без Done новые повторы не накапливаются; nudges продолжают работать в личке;
- Snooze сохраняет серию и источник, включая повторный и custom snooze;
- завершение и создание следующего повтора выполняются одной транзакцией;
- повторные/одновременные нажатия не создают дубликаты;
- в личке действия доступны получателю; в группе — создателю серии;
- явный пропуск одного повтора отсчитывает следующий интервал от момента пропуска;
- удаление серии останавливает её; undo сохраняет режим и источник;
- интервалы в минутах/часах/днях/неделях считаются как прошедшее время; месяцы — по локальному календарю с ограничением последним днём месяца;
- даты доставки сравниваются по фактическому времени, включая разные timezone и переход на зимнее время.

Покрыто автоматическими тестами: создание/отмена/истечение выбора, оба режима,
Done, late/duplicate/concurrent Done, Snooze, restart, сбой записи и rollback,
private/group/ownership, bulk, plain text, календарные и старые серии,
пропуск/undo, timezone migration и DST.

Опубликовано. Живая проверка в Telegram подтверждена пользователем.

Отдельная дальнейшая задача управления сериями:
- смена режима существующей серии и полноценные pause/resume из меню.

## 4. /settings — IN PROGRESS

Нужно довести настройки до полноценного UX.

Локальная проверка 26–28.11.2026:
- полный путь человека и группы через /settings, создание, переименование, создание по новому имени, удаление и доставка старых напоминаний проверен обработчиками и worker с имитацией Telegram;
- исправлен порядок списка получателя при разных UTC-смещениях;
- исправлена обработка ошибок чтения базы при вводе имени/username алиаса, исходный запрос допускает повторный ответ;
- отключено превью ссылок в экранах /settings, включая список напоминаний алиаса, обновление и замену недоступного сообщения;
- полный набор: 1661 passed, 1 skipped;
- исправления опубликованы в v412; бэкап перед деплоем проверен, все 4403 записи напоминаний сохранены.

Живая проверка 26.11.2026 на v411: агент создал временный алиас на аккаунт владельца, проверил пагинацию, переименование, отказ по старому имени, список получателя и доставку двух напоминаний до/после переименования; оба напоминания завершены. Пользователь подтвердил самостоятельное удаление временного алиаса и уборку сообщений. Полный живой путь выбора группы и доставка после удаления алиаса агентом не проверены. Исправление превью опубликовано в v412; пока проверено тестами и наличием нужного кода на сервере.

Опубликовано в v401–v403 — управление алиасами:
- список с пагинацией, отдельный экран каждого алиаса;
- опубликовано в v402: сначала каналы/группы, затем люди; алфавитная сортировка внутри разделов и заголовки на каждой странице;
- создание алиаса человека по @username с подтверждением получателя;
- создание алиаса группы через штатный выбор Telegram, бот должен состоять в группе;
- переименование и удаление только выбранного алиаса, с подтверждением;
- конфликты имён проверяются без учёта регистра в обоих типах алиасов владельца;
- имя не перезаписывает чужой или уже существующий алиас;
- повторные/устаревшие кнопки и параллельные изменения командами безопасно отклоняются;
- черновик и выбор группы переживают restart; отменённый запрос не оживает после ответа Telegram;
- существующие команды и уже созданные напоминания сохраняют поведение;
- реализована кнопка списка активных напоминаний в карточке алиаса: только созданные владельцем для выбранного получателя, по 10 на страницу, обновление и возврат; опубликовано в v403;
- полный прогон: 1538 passed, 1 skipped.

Реализовано и покрыто автоматическими тестами:
- личное меню: время, timezone, повторы уведомлений, алиасы и список напоминаний;
- своё время через ответ на сообщение бота;
- свой timezone через офлайн-алиасы городов или IANA с подтверждением и вопросом о переносе напоминаний;
- включение/выключение nudge для получателя в личке;
- 1–20 промежутков, каждый задаётся отдельно пресетом или своим интервалом;
- черновик списка с сохранением/отменой;
- сессии, черновики и ожидаемый ввод переживают restart, устаревшие кнопки отклоняются;
- настройки фиксируются при основной доставке; выключение действует сразу, включение не оживляет старые уведомления;
- старые reminder/series/settings сохраняются; миграция проверена на копии базы;
- меню v400 проверено вживую пользователем.

Уже сделано:
- read-only экран сначала — DONE;
- fallback time: понятный read-only текст “если время не указано...” — DONE;
- timezone — DONE;
- aliases summary — DONE;
- смена timezone через /settings — DONE;
- default/fallback reminder time через /settings — DONE;
- нормальный UX для смены timezone при отпуске/переезде с migration prompt — MOSTLY DONE.

Остаётся:
- завершить живую проверку алиаса группы и доставки после удаления алиаса; проверить отсутствие превью после публикации патча;
- quick snooze “Завтра” / “Следующий понедельник” must use user default reminder time and show that time in button labels;
- язык кнопок / language preference;
- формат времени: 24h / verbose;
- тестовое напоминание из /settings;
- recurring management entry point из /settings;
- diagnostics/debug entry point только для себя;
- возможно показывать текущие user settings/debug summary только для себя.

## 5. Reply-context reminders — IN PROGRESS

Исправлено и покрыто автоматическими тестами:
- nudge сохраняет reply на исходное сообщение в том же чате;
- чтение из SQLite и создание нового reminder при snooze сохраняют `source_chat_id` / `source_message_id`;
- быстрый и custom snooze, включая повторное откладывание, сохраняют исходный источник;
- для другого чата reply не отправляется; отсутствие/удаление источника не блокирует доставку;
- очистка delivery/nudge уведомлений не удаляет исходное сообщение.

Научить бота создавать полезные напоминания из reply на Telegram-сообщение.

Базовый UX:
- фразы «напомни об этом», «напомни про это сообщение», «напомни через полчаса об этом» должны использовать сообщение, на которое ответил пользователь;
- не сохранять бесполезный текст вроде «об этом сообщении» без контекста;
- при доставке reminder должен содержать понятное описание исходного сообщения;
- по возможности сохранять связь с исходным Telegram-сообщением и отправлять reminder как reply либо давать ссылку/указание на источник.

Локальная обработка без Gemini:
- использовать `reply_to_message.text`;
- использовать caption вложения;
- использовать имя документа/файла;
- учитывать фото, видео, voice и другие типы вложений;
- для forwarded message учитывать автора/источник, если Telegram его предоставляет;
- делать короткий deterministic reminder text для простых случаев.

Gemini fallback:
- подключать только для длинных или неоднозначных сообщений;
- кратко суммаризировать действие, а не пересказывать весь текст;
- ограничивать длину итогового reminder text;
- при timeout/503 честно сообщать о временной ошибке;
- не терять исходный контекст при ошибке Gemini.

Пример:
- reply на PDF с подписью «потом посмотришь со мной job description, Tab 1 их, Tab 2 мой»;
- команда: «напомни через полчаса об этом сообщении»;
- ожидаемый reminder: «посмотреть с Наташей JD PMM PLG July 2026.pdf: Tab 1 — их JD, Tab 2 — мой».

Обязательно покрыть тестами:
- reply на обычный текст;
- reply на документ с caption;
- reply на документ без caption;
- reply на forwarded message;
- отсутствие reply;
- длинный текст с Gemini;
- Gemini temporary failure;
- исходное сообщение удалено к моменту доставки.

## 6. Inbox / незакрытые напоминания — IN PROGRESS

Опубликован список /unfinished и вход из /settings (v409–v411):
- личный /unfinished: доставленные записи с delivered=1 и acked=0, адресованные пользователю;
- /unfinished алиас: только созданные пользователем записи для выбранного получателя, с повторной проверкой алиаса на каждой странице и при завершении;
- сортировка по времени, 8 на страницу без ограничения общего числа;
- обновление, пустой экран, возврат в настройки, сессии переживают restart;
- выполненные и старые snooze-записи исчезают; перенесённая запись появляется после доставки;
- данные напоминаний читаются через SQLite mode=ro, без миграций;
- опубликованы пронумерованные кнопки завершения с обновлением списка, атомарным продолжением серий и проверкой прав;
- компактный пустой экран, получатель в заголовке внешнего списка, номер страницы только при нескольких страницах;
- полный прогон: 1651 passed, 1 skipped.

Дальнейшая задача — snooze/delete из inbox.

## 7. SQLite scalability hardening — TODO

Усилить SQLite под рост данных:

- индексы под due reminders;
- индексы под active/list/delete queries;
- проверить рост таблиц reminder_messages / nudges / recurring;
- безопасные миграции без ручной боли;
- production DB backup discipline.

## 8. Batch preview — TODO

Перед массовым созданием reminders нужен preview:

- preview перед созданием пачки;
- подтверждение / отмена;
- частичные ошибки;
- понятное отображение строк, которые не распарсились;
- защита от случайного массового создания.

## 9. Help/onboarding — TODO

Нормальный help и onboarding:

- /start для нового пользователя;
- /help с реальными примерами;
- onboarding после timezone;
- объяснить plain text, /remind, voice, recurring, groups;
- не заставлять пользователя повторять ввод после setup;
- единый стиль сообщений;
- меньше технических терминов;
- понятные confirmation messages;
- кнопки не должны вести в тупик;
- старые кнопки должны либо работать, либо объяснять, что устарели.

## 10. Repo/package structure cleanup — DONE

Корневую свалку `.py` файлов перенесли в нормальный package layout:

- root `main.py` оставлен как Fly-compatible entrypoint;
- production modules перенесены в `dkreminders_bot/`;
- добавлены package folders: callbacks, commands, domain, integrations, parsing, settings, storage, ui, utils, workers;
- tests updated for packaged imports;
- behavior changes не смешивались с refactor;
- full test suite green after move.

## 11. Убрать _apply_deps/globals постепенно — TODO

Постепенный технический рефакторинг:

- plain_text_remind_flow;
- voice_remind_flow;
- callback flows;
- timezone_features;
- перейти к явным deps/dataclass deps;
- не делать одним большим рискованным рефактором.

## 12. Улучшить wording invalid recurring ordinals — TODO

Сделать понятные ошибки для невалидных recurring формулировок:

- “каждый 32 день”;
- невалидные weekday/month/day;
- RU/EN wording;
- подсказки с правильными примерами.

## 13. Reminder lifecycle / Done-Snooze-Delete consistency — IN PROGRESS

Довести lifecycle до консистентного состояния.

Уже сделано:
- Snooze удаляет sibling delivery/nudge messages, если Telegram позволяет;
- Done удаляет sibling delivery/nudge messages, если Telegram позволяет;
- stale Snooze/Done buttons больше не должны создавать duplicate reminders;
- `Reminder` model читает `delivered` / `acked`, чтобы stale callbacks реально отсеивались;
- custom snooze не должен оставлять активные sibling buttons;
- created reminder action buttons на новых reminders регистрируются как `kind="created"`;
- created action messages деактивируются/удаляются после фактической доставки reminder;
- stale created-action buttons не должны оживлять уже delivered/acked reminder.

Остаётся:
- /list не показывает удалённое/завершённое — проверить и закрепить diagnostics;
- recurring reminders ведут себя правильно;
- undo не восстанавливает не то;
- done/snooze/delete после already deleted/already done — расширить coverage;
- recurring: delete one instance vs delete series;
- recurring + snooze;
- recurring после restart;
- nudge lifecycle;
- production sanity-check после lifecycle patches.

## 14. Callback/data consistency — TODO

Закрепить тестами, что router pattern совпадает с callback_data:

- created_del;
- created_resched;
- created_snooze;
- del;
- undo;
- selfremind;
- custom date/time;
- старые callback-и должны либо работать, либо честно говорить, что устарели;
- не должно быть unknown-option из-за несовпадения callback_data и pattern.

## 15. Групповые напоминания и self-remind — TODO

Отдельный крупный функциональный блок.

Флоу:
- “Напомнить мне лично” из группы;
- обычное групповое напоминание;
- reminder создаётся в личку, но из группового контекста.

Edge-cases:
- если пользователь не писал боту в личку;
- если пользователь уже знаком;
- source chat/group корректно сохраняется;
- callback нажимает другой человек;
- reminder создаётся в личку, но из группового контекста;
- popup/message тексты понятные;
- “Напомнить мне лично” не ломает групповой reminder;
- self-remind callback_data и router pattern совпадают;
- cancel/back в self-remind flow;
- обычное напоминание vs напоминание до события внутри self-remind.

## 16. Access control audit — TODO

Общий security/pass по всем флоу:

- /list alias / username;
- delete по list_ids;
- кнопки delete/snooze/done для reminders в чужих чатах;
- self-remind из групп;
- user-alias/chat-alias owner scope;
- callback нажал не тот пользователь;
- reminder создан в группе, действие нажато в личке или наоборот;
- нельзя удалить/сдвинуть чужой reminder через старую кнопку.

## 17. Voice UX polish — TODO

Отдельный большой блок по voice reminders:

- timezone gate для voice reminders;
- скачивание voice;
- transcription;
- Gemini retries;
- alias prompt;
- fallback;
- ошибки квоты;
- длинные voice;
- групповые voice;
- если Gemini вернул невалидный /remind текст — честная ошибка;
- логировать normalized voice text;
- возможно показывать “Я услышал: ...” перед созданием;
- Gemini quota/transient/model errors;
- fallback, если transcription/normalization упал;
- не создавать reminder из мусорной расшифровки.

Следующий вероятный приоритет:
- проверить, что voice reminders не обходят timezone onboarding и не создают reminder в implicit CET.

## 18. Plain text / Gemini / fallback — TODO

Plain text уже работает с timezone, но остаётся полировка:

- когда использовать local parser;
- когда Gemini;
- когда fallback;
- защита от Gemini quota/transient/model errors;
- не создавать reminder из обычной болтовни;
- нормально объяснять “я не понял”;
- логировать source нормализации;
- тесты на реальные фразы;
- alias в plain text;
- конфликт alias vs дата/время.

## 19. Recurring reminders — TODO

Повторяющиеся reminders — один из самых рискованных кусков.

Core behavior:
- “каждый день в 9”;
- “каждый понедельник”;
- “каждые 2 недели”;
- recurring + timezone;
- recurring + delete one instance;
- recurring + delete series;
- recurring + snooze;
- recurring + миграция timezone;
- recurring после restart;
- recurring + list/delete/undo;
- recurring + lifecycle consistency.

Recurring management UX:
- отдельный экран управления повторяющимися напоминаниями;
- список активных серий;
- показывать template_id / текст / human schedule / next instance / target chat;
- выключить/поставить на паузу серию;
- включить обратно;
- удалить ближайшее срабатывание;
- удалить всю серию;
- изменить текст;
- изменить время/schedule;
- entry point из /settings;
- entry point из /list, если reminder recurring;
- чётко различать “удалить ближайшее” и “удалить всю серию”;
- access control для group/private/created_by;
- тесты на private/group/created_by/undo/stale callbacks.

## 20. Snooze / reschedule UX — TODO

Полировка snooze/reschedule:

- snooze кнопки после созданного reminder;
- custom snooze calendar;
- custom time picker;
- back/cancel;
- защита от старых callback;
- не показывать бесполезные кнопки после удаления/выполнения;
- понятные тексты после переноса.

## 21. List / delete / undo — TODO

Довести до железобетона:

- /list в личке;
- /list в группе;
- список created by me / for this chat;
- delete single;
- delete recurring instance;
- delete recurring series;
- undo delete;
- старые callback-и;
- индексы после удаления;
- пустые списки.

Diagnostics / debug history — опубликовано в v404:
- нормальный /list остаётся чистым и показывает только user-facing active reminders;
- `/debug_reminders` и `/history`: только в личке, каждый пользователь видит только свои созданные напоминания; межпользовательского admin-режима нет;
- последние 20 сохранённых reminders, созданных текущим пользователем; фильтр по собственному алиасу или известному @username;
- поля: id, text, remind_at, delivered, acked, nudge_count, sent_at, template_id, delivery_state;
- показать количество tracked Telegram messages по kind: created / delivery / nudge;
- read-only, без мутаций;
- не раскрывать чужие reminders;
- страницы по 5 записей, обновление; сессия 30 минут, чужие/старые кнопки отклоняются;
- SQLite mode=ro, без миграции, токены скрываются в ошибках;
- тесты private/group, alias/created_by boundaries, пустой истории, статусов, tracked messages, пагинации и ошибок чтения;
- копия production: 6 авторов и 9 фильтров алиасов, хеш базы не изменился;
- полный прогон: 1564 passed, 1 skipped.

## 22. Алисы чатов и пользователей — TODO

Бэклог по aliases:

- linkchat;
- linkuser;
- aliases;
- unalias;
- renamealias;
- owner-scope, чтобы алиасы разных людей не конфликтовали;
- запрет плохих alias-ов;
- конфликт alias vs дата/время;
- alias в voice/plain text.

## 23. “Напоминание до события” — TODO

Флоу:
- обычное напоминание;
- напоминание до события.

Нужно стабилизировать:
- парсинг даты события из текста;
- today/tomorrow/послезавтра/сегодня/завтра;
- dd.mm HH:MM;
- month name RU/EN;
- кнопки: за сутки / 10 часов / 3 часа / 1 час / 20 минут / custom;
- custom offset;
- fallback, если дату события не понял;
- “завтра/сегодня” считать от времени исходного сообщения, не от времени клика;
- тесты на RU/EN даты;
- интеграция с self-remind flow.

## 24. Production observability — IN PROGRESS

Read-only `/debug_reminders` / `/history` опубликованы в v404 (подробности в разделе 21). Серверные проверки пройдены. Остальные пункты остаются в бэклоге.

Логирование и prod visibility:

- reminder created;
- reminder delivered;
- reminder failed/retried;
- list command target type: self/chat-alias/user-alias/username;
- timezone onboarding started/completed;
- plain text normalization source: local/local_relative/gemini/fallback;
- debug-команды/SQL-команды для проверки active/future/undelivered reminders;
- посмотреть активные reminders конкретного user/chat;
- посмотреть последние delivered/acked/nudged reminders;
- посмотреть tracked reminder_messages by kind;
- посмотреть timezone/settings пользователя;
- посмотреть pending recurring;
- dry-run due reminders;
- аккуратная debug-команда только для себя;
- health-ish prod checks после deploy.

## 25. Тестовая инфраструктура — RULE

Постоянное правило:

- каждая новая логика = тест вместе с кодом;
- тесты коммитятся вместе с функциональным изменением.

Особенно нужны тесты на:
- wiring handlers;
- callback_data;
- callback patterns;
- private vs group;
- timezone;
- recurring;
- delete/undo;
- old/stale callbacks;
- negative paths;
- access control;
- prod-risk edge cases.

## 26. DB migration discipline — RULE

Постоянное правило:

- миграции идемпотентные;
- тесты на schema changes;
- backup перед deploy/ручными DB-операциями;
- не удалять данные без backup;
- не смешивать рискованную миграцию с большим UX-рефактором;
- не удалять строки настроек, если можно обнулить конкретное поле;
- ручные SQLite-команды через fly ssh console давать без heredoc, чтобы zsh не зависал.

## Suggested next order

1. Verify alias management in `/settings` in Telegram after publication.
2. Verify `/debug_reminders` / `/history` in Telegram after publication; further production logging stays in section 24.
3. Recurring management UX: list series, pause/resume, delete next occurrence, delete whole series, edit schedule/text.
4. Remaining `/settings` UX: test delivery, language/time format preferences, series and diagnostics entry points.
5. Voice UX polish: timezone gate for voice reminders.
6. Reminder lifecycle / Done-Snooze-Delete consistency: remaining recurring/undo/nudge edge cases.
7. Callback/data consistency.
8. Access control audit.
9. Групповые напоминания и self-remind.
10. “Напоминание до события”.
