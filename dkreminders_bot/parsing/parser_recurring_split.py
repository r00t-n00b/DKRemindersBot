"""Find an explicit recurrence rule before its task without requiring a dash."""

import re

from dkreminders_bot.parsing.parser_lexicon import (
    INTERVAL_UNITS_EN, INTERVAL_UNITS_RU, RECURRING_INTERVAL_NUMBER_WORDS,
    RECURRING_SIMPLE_ALIASES, WEEKDAY_EN, WEEKDAY_RU,
)


def _alternatives(values):
    return '|'.join(re.escape(v) for v in sorted(values, key=len, reverse=True))


_NUMBER = rf"(?:\d+|{_alternatives(RECURRING_INTERVAL_NUMBER_WORDS)})"
_UNIT = _alternatives(set(INTERVAL_UNITS_EN) | set(INTERVAL_UNITS_RU) | {'year', 'год', 'года'})
_WEEKDAY = _alternatives(set(WEEKDAY_EN) | set(WEEKDAY_RU))
_ALIASES = _alternatives(RECURRING_SIMPLE_ALIASES | {'yearly', 'biweekly', 'fortnightly'})
_RULE = (
    rf"(?:(?:кажд\w*|every)\s+{_NUMBER}\s+(?:{_UNIT})|"
    rf"(?:кажд\w*|every)\s+(?:{_WEEKDAY})|"
    r"every\s+other\s+weeks?|раз\s+в\s+(?:две|2)\s+недел(?:ю|и|ь)|"
    r"(?:кажд\w*|every)\s+(?:полчаса|half\s+(?:an\s+)?hour)|"
    r"(?:кажд\w*|every)\s+(?:месяц\w*|months?)(?:\s+\d{1,2})?|"
    rf"(?:кажд\w*|every)\s+(?:{_UNIT})|{_ALIASES})"
)
_INPUT = re.compile(
    rf"^(?P<rule>{_RULE})(?:\s+(?:(?:в|at)\s+)?(?P<time>\d{{1,2}}[:.]\d{{2}}))?"
    r"\s+(?:[-–—]\s+)?(?P<body>\S.*)$",
    re.IGNORECASE | re.DOTALL,
)


def split_recurring_input(raw):
    """Return a safe rule/task boundary, or None for other recurrence grammar.

    Explicitly delimited complex rules are left to the existing parser. In
    particular, never shorten a rule containing unrecognized date/time tokens.
    """
    match = _INPUT.fullmatch((raw or '').strip())
    if not match:
        return None
    body = match['body'].strip()
    if body in {'-', '–', '—'} or re.match(
        r'^(?:(?:в|at)\s+\d|(?:on|and|и|число|числа)\b|\d)', body, re.IGNORECASE,
    ):
        return None
    rule = match['rule']
    if match['time']:
        hour, minute = map(int, re.split('[:.]', match['time']))
        if not (0 <= hour < 24 and 0 <= minute < 60):
            raise ValueError('Неверное время повторяющегося напоминания')
        rule += f' {hour:02d}:{minute:02d}'
    return rule, body
