"""Maintenance periods must work from real text input through series creation."""

import json
from datetime import datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from test_completion_recurrence import env, Message, choose, rows, worker_once, click
from dkreminders_bot.domain.recurrence import next_after_completion


CASES = [
    ('каждые две недели', 'проверить остаток соли в Kinetico, при необходимости пополнить.', 2, 'weeks', (2026, 6, 26)),
    ('каждый месяц', 'проверить индикаторы ресурса фильтров ARTIK Paradise и Quooker CUBE, осмотреть все системы на предмет протечек.', 1, 'months', (2026, 7, 12)),
    ('каждые 6 месяцев', 'вызвать мастера для проверки и при необходимости замены механического предфильтра перед Kinetico.', 6, 'months', (2026, 12, 12)),
    ('каждый год', 'провести обслуживание ARTIK Paradise с заменой фильтров и санитарной обработкой, заменить фильтр Quooker CUBE, очистить его вентилятор и уточнить необходимость обслуживания Quooker PRO3.', 12, 'months', (2027, 6, 12)),
]
CASES += [
    ('каждые 2 недели', *CASES[0][1:]),
    ('каждые шесть месяцев', *CASES[2][1:]),
]


@pytest.mark.asyncio
@pytest.mark.parametrize('period,body,value,unit,date,mode', [
    (*case, mode) for case in CASES for mode in
    (['schedule', 'completion'] if case[2] in {2, 6} else ['schedule'])
])
@pytest.mark.parametrize('plain', [False, True])
async def test_maintenance_period_creates_exact_series(env, monkeypatch, period, body, value, unit, date, mode, plain):
    ai_calls = []

    async def no_ai(*args, **kwargs):
        ai_calls.append(args)
        raise AssertionError('Explicit maintenance intervals must be parsed locally')

    monkeypatch.setattr(env.m, 'normalize_plain_text_reminder_with_gemini', no_ai)
    env.m.set_user_default_time(456, 8, 45)
    raw = f'{period} — {body}'
    message = Message(raw if plain else '/remind ' + raw)
    update = SimpleNamespace(effective_message=message, message=message, effective_chat=message.chat,
                             effective_user=SimpleNamespace(id=456, username='test', first_name='T', last_name='U'))
    handler = env.m.plain_text_remind_command if plain else env.m.remind_command
    await handler(update, env.context)
    calendar_pattern = {1: 'monthly', 12: 'yearly'}.get(value)
    if calendar_pattern is None:
        assert not rows(env)
        await choose(env, message, mode)
    else:
        assert len(rows(env)) == 1
        assert 'Ок, создал повторяющееся напоминание.' in message.replies[-1][0]
    template = rows(env, 'recurring_templates')[0]
    payload = json.loads(template['payload'])
    if calendar_pattern:
        assert template['pattern_type'] == calendar_pattern
        assert payload == ({'day': 12} if value == 1 else {'month': 6, 'day': 12})
    else:
        assert payload == {'value': value, 'unit': unit, 'recurrence_mode': mode}
        assert template['pattern_type'] == 'interval'
    reminder = rows(env)[0]
    assert reminder['text'] == body
    assert reminder['chat_id'] == 456
    expected = datetime(*date, 8, 45, tzinfo=ZoneInfo('Europe/Madrid'))
    assert datetime.fromisoformat(reminder['remind_at']) == expected
    assert not ai_calls
    env.clock['now'] = expected
    await worker_once(env)
    assert env.bot.sent[-1]['text'] == body
    if mode == 'schedule':
        following = env.m.compute_next_occurrence(template['pattern_type'], payload, 8, 45, expected)
    else:
        assert len(rows(env)) == 1
        env.clock['now'] += timedelta(days=2, hours=3)
        await click(env, f"done:{reminder['id']}")
        following = next_after_completion(payload, env.clock['now'], 'Europe/Madrid')
    next_dates = {2: (2026, 7, 10), 1: (2026, 8, 12), 6: (2027, 6, 12), 12: (2028, 6, 12)}
    next_expected = datetime(*next_dates[value], 8, 45, tzinfo=ZoneInfo('Europe/Madrid'))
    if mode == 'completion':
        next_expected += timedelta(days=2, hours=3)
    assert following == next_expected
    assert len(rows(env)) == 2
    assert datetime.fromisoformat(rows(env)[1]['remind_at']) == next_expected
    assert rows(env)[1]['text'] == body


@pytest.mark.parametrize('period,base,expected', [
    ('каждый месяц', '2026-01-31T12:00:00+01:00', '2026-02-28T08:45:00+01:00'),
    ('каждые 6 месяцев', '2026-08-31T12:00:00+02:00', '2027-02-28T08:45:00+01:00'),
    ('каждый год', '2028-02-29T12:00:00+01:00', '2032-02-29T08:45:00+01:00'),
])
def test_maintenance_calendar_boundaries(env, period, base, expected):
    first, *_ = env.m.parse_recurring(period + ' - обслуживание', datetime.fromisoformat(base), default_time=(8, 45))
    assert first == datetime.fromisoformat(expected)


@pytest.mark.parametrize('separator', ['-', '–', '—'])
def test_maintenance_explicit_time_and_separator(env, separator):
    raw = f'каждые 6 месяцев в 14:30 {separator} проверить фильтр — Kinetico'
    first, body, pattern, payload, hour, minute = env.m.parse_recurring(raw, env.clock['now'])
    assert first == datetime(2026, 12, 12, 14, 30, tzinfo=ZoneInfo('Europe/Madrid'))
    assert body == 'проверить фильтр — Kinetico'
    assert (pattern, payload, hour, minute) == ('interval', {'value': 6, 'unit': 'months'}, 14, 30)


def test_period_inside_task_is_not_a_recurring_schedule(env):
    assert not env.m.looks_like_recurring('завтра - обсудить обслуживание каждые две недели')


@pytest.mark.parametrize('period,value,unit', [
    ('каждые два часа', 2, 'hours'),
    ('каждые три дня', 3, 'days'),
    ('каждые четыре недели', 4, 'weeks'),
    ('каждые шесть месяцев', 6, 'months'),
    ('каждые двенадцать месяцев', 12, 'months'),
])
def test_spoken_numbers_use_existing_interval_parser(env, period, value, unit):
    _, text, pattern, payload, *_ = env.m.parse_recurring(period + ' - купить два фильтра', env.clock['now'])
    assert (pattern, payload, text) == ('interval', {'value': value, 'unit': unit}, 'купить два фильтра')


@pytest.mark.parametrize('period,pattern', [('каждый месяц', 'monthly'), ('каждый год', 'yearly')])
def test_calendar_phrases_keep_existing_first_occurrence(env, period, pattern):
    now = env.clock['now'].replace(hour=8)
    first, _, parsed_pattern, *_ = env.m.parse_recurring(period + ' - обслуживание', now, default_time=(8, 45))
    assert first == now.replace(minute=45)
    assert parsed_pattern == pattern
