"""Local plain-text reminder normalization before Gemini fallback."""

import re
from typing import Optional

from dkreminders_bot.parsing.parser_lexicon import MONTH_EN, WEEKDAY_EN, WEEKDAY_RU, RECURRING_INTERVAL_NUMBER_WORDS
from dkreminders_bot.parsing.parser_recurring import parse_recurring


RU_MONTHS = (
    "января|февраля|марта|апреля|мая|июня|июля|августа|"
    "сентября|октября|ноября|декабря"
)

RU_RELATIVE_UNITS = (
    "полчаса|"
    "полтора\\s+часа|полторы\\s+часа|"
    "минуту|минуты|минут|"
    "час|часа|часов|"
    "день|дня|дней|"
    "неделю|недели|недель|"
    "месяц|месяца|месяцев|"
    "год|года|лет"
)


def _strip_plain_text_reminder_prefix(raw_text: str) -> str:
    return re.sub(
        r"^\s*(?:(?:напомни|напоминай)(?:\s+мне)?|напомнить(?:\s+мне)?|remind(?:\s+me)?(?:\s+to)?)\s+",
        "",
        raw_text,
        flags=re.IGNORECASE,
    ).strip()


def _format_time(hour_raw: str, minute_raw: str | None) -> Optional[str]:
    hour = int(hour_raw)
    minute = int(minute_raw or "0")
    if not (0 <= hour < 24 and 0 <= minute < 60):
        return None
    return f"{hour}:{minute:02d}"


def _validated(expr: str, reminder_text: str, *, parse_date_time_smart, get_now) -> Optional[str]:
    expr = (expr or "").strip()
    reminder_text = (reminder_text or "").strip()
    if not expr or not reminder_text:
        return None

    normalized = f"{expr} - {reminder_text}"
    try:
        parse_date_time_smart(normalized, get_now())
    except Exception:
        return None
    return normalized


def normalize_plain_text_reminder_locally(
    raw_text: str,
    *,
    split_expr_and_text,
    parse_date_time_smart,
    get_now,
) -> Optional[str]:
    """Fast local path for explicit plain-text reminders before Gemini.

    Keeps broad ambiguous phrases on Gemini, but handles deterministic cases:
    - "напомни в 13.46 рейд" -> "13:46 - рейд"
    - "напомни завтра 13.46 рейд" -> "завтра 13:46 - рейд"
    - "напомни 1 октября в 13.46 страховка" -> "1 октября в 13:46 - страховка"
    """

    candidate = (raw_text or "").strip()
    if not candidate:
        return None

    candidate = _strip_plain_text_reminder_prefix(candidate)
    if not candidate:
        return None

    next_week = re.fullmatch(
        r"(?P<date>(?:на\s+)?следующ(?:ей\s+неделе|ая\s+неделя|ую\s+неделю)|next\s+week)"
        r"(?:\s+(?:(?:в|at)\s+)?(?P<hour>\d{1,2})(?:[:.](?P<minute>\d{2}))?)?"
        r"\s+(?:-\s*)?(?P<body>.+)",
        candidate,
        flags=re.IGNORECASE,
    )
    if next_week:
        expr = next_week["date"]
        if next_week["hour"] is not None:
            time_value = _format_time(next_week["hour"], next_week["minute"])
            if time_value is None:
                return None
            expr += " " + time_value
        return _validated(
            expr, next_week["body"],
            parse_date_time_smart=parse_date_time_smart, get_now=get_now,
        )

    # Explicit intervals have an unambiguous boundary before their action text.
    recurring = re.fullmatch(
        r"(?P<expr>(?:каждые?\s+полчаса)|"
        rf"(?:кажд\w*|every)\s+(?:(?:[1-9]\d*|{'|'.join(RECURRING_INTERVAL_NUMBER_WORDS)})\s+)?"
        r"(?:минуту|минуты|минут|минута|часов|часа|час|день|дней|дня|неделю|недель|недели|месяц|месяцев|месяца|год|года|minutes?|hours?|days?|weeks?|months?|year))"
        r"(?:\s+(?P<time>(?:(?:в|at)\s+)?\d{1,2}:\d{2}))?"
        r"\s+(?:[-–—]\s*)?(?P<body>.+)",
        candidate, flags=re.IGNORECASE,
    )
    if recurring:
        expr = recurring.group("expr")
        if "полчаса" in expr.lower():
            expr = "every 30 minutes"
        if recurring.group("time"):
            expr += " " + recurring.group("time")
        normalized = f"{expr} - {recurring.group('body')}"
        try:
            parse_recurring(normalized, get_now())
        except ValueError:
            pass
        else:
            return normalized

    # Deterministic Russian relative reminders without dash:
    # - "напомни через неделю трансфернуть всех кто ценный"
    # - "напомни добить трейды через час"
    relative_expr = rf"через\s+(?:(?:\d+|одну|один|два|две|три|четыре|пять)\s+)?(?:{RU_RELATIVE_UNITS})"
    relative_expr_without_minutes = (
        r"через\s+(?:(?:\d+|одну|один|два|две|три|четыре|пять)\s+)?(?:"
        r"полчаса|"
        r"полтора\s+часа|полторы\s+часа|"
        r"час|часа|часов|"
        r"день|дня|дней|"
        r"неделю|недели|недель|"
        r"месяц|месяца|месяцев|"
        r"год|года|лет"
        r")"
    )

    # Russian one-and-a-half-hour duration.
    # Normalize explicitly to minutes so the downstream parser does not
    # confuse it with a recurring "every 90 minutes" reminder.
    m = re.match(
        r"^\s*через\s+полтор(?:а|ы)\s+часа\s+(?P<text>.+)$",
        candidate,
        flags=re.IGNORECASE,
    )
    if m:
        return _validated(
            "in 90 minutes",
            m.group("text"),
            parse_date_time_smart=parse_date_time_smart,
            get_now=get_now,
        )

    # Compound Russian duration:
    # - "через 11 часов и 20 минут зачекинить всех на рейс"
    # - "через 11 часов 20 минут зачекинить всех на рейс"
    #
    # This must run before the single-unit relative matcher below,
    # otherwise it would consume only "через 11 часов".
    m = re.match(
        r"^\s*через\s+"
        r"(?P<hours>\d+)\s+(?P<hours_unit>час|часа|часов|ч)\s+"
        r"(?:и\s+)?"
        r"(?P<minutes>\d+)\s+(?P<minutes_unit>минуту|минуты|минут|мин|м)\s+"
        r"(?P<text>.+)$",
        candidate,
        flags=re.IGNORECASE,
    )
    if m:
        expr = (
            f"через {m.group('hours')} {m.group('hours_unit')} "
            f"{m.group('minutes')} {m.group('minutes_unit')}"
        )
        return _validated(
            expr,
            m.group("text"),
            parse_date_time_smart=parse_date_time_smart,
            get_now=get_now,
        )

    # Short duration notation after "через":
    # "через 11.20 ..." / "через 11:20 ..." means
    # 11 hours and 20 minutes, not clock time 11:20.
    m = re.match(
        r"^\s*через\s+"
        r"(?P<hours>\d{1,3})[.:](?P<minutes>\d{2})\s+"
        r"(?P<text>.+)$",
        candidate,
        flags=re.IGNORECASE,
    )
    if m:
        hours = int(m.group("hours"))
        minutes = int(m.group("minutes"))

        if 0 <= minutes < 60:
            return _validated(
                f"через {hours} часов {minutes} минут",
                m.group("text"),
                parse_date_time_smart=parse_date_time_smart,
                get_now=get_now,
            )

    m = re.match(
        rf"^\s*(?P<expr>{relative_expr_without_minutes})\s+(?P<text>.+)$",
        candidate,
        flags=re.IGNORECASE,
    )
    if m:
        return _validated(
            m.group("expr"),
            m.group("text"),
            parse_date_time_smart=parse_date_time_smart,
            get_now=get_now,
        )

    # Do not let a trailing relative phrase steal priority from an explicit
    # date/weekday at the beginning:
    # - "в пятницу попросить ... через неделю"
    # - "9 сентября понять ... через неделю"
    #
    # The trailing-relative fallback is intentionally handled later.

    # Deterministic weekday reminders without explicit time:
    # - "напомни в воскресенье подумать, что делать с рейд днем"
    # - "напомни воскресенье подумать, что делать с рейд днем"
    # - "remind me next Sunday plan raids"
    m = re.match(
        r"^\s*(?:в\s+)?(?P<next>следующий|следующая|следующее|следующие|next)\s+"
        r"(?P<weekday>[a-zа-яё]+)\s+"
        r"(?P<text>.+)$",
        candidate,
        flags=re.IGNORECASE,
    )
    if m:
        weekday = m.group("weekday").lower()
        reminder_text = m.group("text").strip()
        if (
            weekday in WEEKDAY_EN or weekday in WEEKDAY_RU
        ) and not re.match(r"^(?:(?:в|at)\s+)?\d{1,2}(?:(?:[:.])\d{2})?(?:\s+|$)", reminder_text):
            return _validated(
                f"{m.group('next')} {weekday}",
                reminder_text,
                parse_date_time_smart=parse_date_time_smart,
                get_now=get_now,
            )

    m = re.match(
        r"^\s*(?:в\s+)?(?P<weekday>[a-zа-яё]+)\s+"
        r"(?P<text>.+)$",
        candidate,
        flags=re.IGNORECASE,
    )
    if m:
        weekday = m.group("weekday").lower()
        reminder_text = m.group("text").strip()
        if (
            weekday in WEEKDAY_EN or weekday in WEEKDAY_RU
        ) and not re.match(r"^(?:(?:в|at)\s+)?\d{1,2}(?:(?:[:.])\d{2})?(?:\s+|$)", reminder_text):
            return _validated(
                f"в {weekday}",
                reminder_text,
                parse_date_time_smart=parse_date_time_smart,
                get_now=get_now,
            )

    m = re.match(
        r"^\s*(?P<date>сегодня|завтра|послезавтра|today|tomorrow|day after tomorrow)\s+"
        r"(?:(?:в|at)\s+)?"
        r"(?P<hour>\d{1,2})(?:(?:[:.])(?P<minute>\d{2}))?\s+"
        r"(?P<text>.+)$",
        candidate,
        flags=re.IGNORECASE,
    )
    if m:
        time_value = _format_time(m.group("hour"), m.group("minute"))
        if time_value:
            return _validated(
                f"{m.group('date')} {time_value}",
                m.group("text"),
                parse_date_time_smart=parse_date_time_smart,
                get_now=get_now,
            )

    m = re.match(
        r"^\s*(?:в\s+)?(?P<next>следующий|следующая|следующее|следующие|next)\s+"
        r"(?P<weekday>[a-zа-яё]+)\s+"
        r"(?:(?:в|at)\s+)?"
        r"(?P<hour>\d{1,2})(?:(?:[:.])(?P<minute>\d{2}))?\s+"
        r"(?P<text>.+)$",
        candidate,
        flags=re.IGNORECASE,
    )
    if m:
        weekday = m.group("weekday").lower()
        if weekday in WEEKDAY_EN or weekday in WEEKDAY_RU:
            time_value = _format_time(m.group("hour"), m.group("minute"))
            if time_value:
                return _validated(
                    f"{m.group('next')} {weekday} {time_value}",
                    m.group("text"),
                    parse_date_time_smart=parse_date_time_smart,
                    get_now=get_now,
                )

    m = re.match(
        r"^\s*(?:в\s+)?(?P<weekday>[a-zа-яё]+)\s+"
        r"(?:(?:в|at)\s+)?"
        r"(?P<hour>\d{1,2})(?:(?:[:.])(?P<minute>\d{2}))?\s+"
        r"(?P<text>.+)$",
        candidate,
        flags=re.IGNORECASE,
    )
    if m:
        weekday = m.group("weekday").lower()
        if weekday in WEEKDAY_EN or weekday in WEEKDAY_RU:
            time_value = _format_time(m.group("hour"), m.group("minute"))
            if time_value:
                return _validated(
                    f"в {weekday} {time_value}",
                    m.group("text"),
                    parse_date_time_smart=parse_date_time_smart,
                    get_now=get_now,
                )

    m = re.match(
        rf"^\s*(?P<day>\d{{1,2}})\s+(?P<month>{RU_MONTHS})\s+"
        rf"(?:(?:в)\s+)?(?P<hour>\d{{1,2}})(?:(?:[:.])(?P<minute>\d{{2}}))\s+"
        rf"(?P<text>.+)$",
        candidate,
        flags=re.IGNORECASE,
    )
    if m:
        time_value = _format_time(m.group("hour"), m.group("minute"))
        if time_value:
            return _validated(
                f"{m.group('day')} {m.group('month')} в {time_value}",
                m.group("text"),
                parse_date_time_smart=parse_date_time_smart,
                get_now=get_now,
            )

    m = re.match(
        rf"^\s*(?P<day>\d{{1,2}})\s+(?P<month>{RU_MONTHS})\s+(?P<text>.+)$",
        candidate,
        flags=re.IGNORECASE,
    )
    if m:
        try:
            expr, reminder_text = split_expr_and_text(candidate)
            parse_date_time_smart(candidate, get_now())
        except Exception:
            return None

        expr = expr.strip()
        reminder_text = reminder_text.strip()
        if not expr or not reminder_text:
            return None
        return f"{expr} - {reminder_text}"

    m = re.match(
        r"^\s*(?P<day>\d{1,2})\s+(?P<month>[a-z]+)\s+"
        r"(?:(?:at)\s+)?(?P<hour>\d{1,2})(?:(?:[:.])(?P<minute>\d{2}))\s+"
        r"(?P<text>.+)$",
        candidate,
        flags=re.IGNORECASE,
    )
    if m and m.group("month").lower() in MONTH_EN:
        time_value = _format_time(m.group("hour"), m.group("minute"))
        if time_value:
            return _validated(
                f"{m.group('day')} {m.group('month')} {time_value}",
                m.group("text"),
                parse_date_time_smart=parse_date_time_smart,
                get_now=get_now,
            )

    m = re.match(
        r"^\s*(?P<day>\d{1,2})\s+(?P<month>[a-z]+)\s+(?P<text>.+)$",
        candidate,
        flags=re.IGNORECASE,
    )
    if m and m.group("month").lower() in MONTH_EN:
        try:
            expr, reminder_text = split_expr_and_text(candidate)
            parse_date_time_smart(candidate, get_now())
        except Exception:
            return None

        expr = expr.strip()
        reminder_text = reminder_text.strip()
        if not expr or not reminder_text:
            return None
        return f"{expr} - {reminder_text}"

    m = re.match(
        r"^\s*(?:(?:в|at)\s+)?"
        r"(?P<hour>\d{1,2})(?:[:.])(?P<minute>\d{2})\s+"
        r"(?P<text>.+)$",
        candidate,
        flags=re.IGNORECASE,
    )
    if m:
        time_value = _format_time(m.group("hour"), m.group("minute"))
        if time_value:
            return _validated(
                time_value,
                m.group("text"),
                parse_date_time_smart=parse_date_time_smart,
                get_now=get_now,
            )

    m = re.match(
        r"^\s*(?:в|at)\s+"
        r"(?P<hour>\d{1,2})\s+"
        r"(?P<text>.+)$",
        candidate,
        flags=re.IGNORECASE,
    )
    if m:
        time_value = _format_time(m.group("hour"), None)
        if time_value:
            return _validated(
                time_value,
                m.group("text"),
                parse_date_time_smart=parse_date_time_smart,
                get_now=get_now,
            )

    # Trailing relative expression is a fallback only after all explicit
    # date/time-at-the-start forms have had a chance to match.
    m = re.match(
        rf"^\s*(?P<text>.+?)\s+(?P<expr>{relative_expr})\s*$",
        candidate,
        flags=re.IGNORECASE,
    )
    if m:
        return _validated(
            m.group("expr"),
            m.group("text"),
            parse_date_time_smart=parse_date_time_smart,
            get_now=get_now,
        )

    return None
