"""Exercise separator-free recurring input through storage and delivery."""

from datetime import datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from test_completion_recurrence import env, Message, choose, rows, worker_once
from dkreminders_bot.parsing.parser_lexicon import RECURRING_SIMPLE_ALIASES


@pytest.mark.asyncio
@pytest.mark.parametrize('plain', [False, True])
@pytest.mark.parametrize('body', ['дать витамин Д малому', 'дать витамин Д - малому'])
@pytest.mark.parametrize('rule,pattern,expected', [
    ('каждый день в 09:30', 'daily', (2026, 6, 13, 9, 30)),
    ('каждый день в 18:30', 'daily', (2026, 6, 12, 18, 30)),
    ('каждые две недели', 'interval', (2026, 6, 26, 10, 0)),
    ('каждые 6 месяцев', 'interval', (2026, 12, 12, 10, 0)),
    ('каждый месяц', 'monthly', (2026, 7, 12, 10, 0)),
    ('каждый год', 'yearly', (2027, 6, 12, 10, 0)),
    ('каждый понедельник в 09:30', 'weekly', (2026, 6, 15, 9, 30)),
])
async def test_separator_free_rule_creates_and_delivers(env, monkeypatch, plain, body, rule, pattern, expected):
    calls = []

    async def no_ai(*args, **kwargs):
        calls.append(args)
        raise AssertionError('Explicit recurrence does not need AI')

    monkeypatch.setattr(env.m, 'normalize_plain_text_reminder_with_gemini', no_ai)
    message = Message(('' if plain else '/remind ') + rule + ' ' + body)
    update = SimpleNamespace(message=message, effective_message=message, effective_chat=message.chat,
                             effective_user=SimpleNamespace(id=456, username='test', first_name='T', last_name='U'))
    await (env.m.plain_text_remind_command if plain else env.m.remind_command)(update, env.context)
    if pattern == 'interval':
        await choose(env, message, 'schedule')
    assert not calls
    reminder = rows(env)[0]
    first = datetime(*expected, tzinfo=ZoneInfo('Europe/Madrid'))
    assert datetime.fromisoformat(reminder['remind_at']) == first
    assert reminder['text'] == body and reminder['chat_id'] == 456
    assert rows(env, 'recurring_templates')[0]['pattern_type'] == pattern
    env.clock['now'] = first
    await worker_once(env)
    assert env.bot.sent[-1]['text'] == body
    assert len(rows(env)) == 2
    assert datetime.fromisoformat(rows(env)[1]['remind_at']) > first


@pytest.mark.parametrize('alias', sorted(RECURRING_SIMPLE_ALIASES))
def test_simple_alias_without_separator(env, alias):
    result = env.m.parse_recurring(alias + ' проверить фильтр', env.clock['now'])
    assert result[1] == 'проверить фильтр'


@pytest.mark.parametrize('rule', ['каждый день в 25:30', 'каждый день в 09:99', 'каждый день в 09:30'])
def test_invalid_time_or_missing_task_rejected(env, rule):
    raw = rule if rule.endswith('09:30') else rule + ' дать витамин'
    with pytest.raises(ValueError):
        env.m.parse_recurring(raw, env.clock['now'])


@pytest.mark.asyncio
@pytest.mark.parametrize('target', ['self', 'alias', 'group'])
async def test_daily_without_separator_preserves_target(env, target):
    destination = -100 if target == 'group' else 456
    prefix = ''
    if target == 'alias':
        env.m.set_user_alias('Друг', 999, 999, 'friend', 456)
        destination, prefix = 999, 'Друг '
    message = Message('/remind ' + prefix + 'каждый день в 09:30 дать витамин Д малому', -100 if target == 'group' else 456)
    update = SimpleNamespace(message=message, effective_message=message, effective_chat=message.chat,
                             effective_user=SimpleNamespace(id=456, username='test', first_name='T', last_name='U'))
    await env.m.remind_command(update, env.context)
    assert rows(env)[0]['chat_id'] == destination
    assert rows(env)[0]['text'] == 'дать витамин Д малому'
    assert datetime.fromisoformat(rows(env)[0]['remind_at']).strftime('%H:%M') == '09:30'


@pytest.mark.asyncio
async def test_bulk_daily_without_separator(env):
    message = Message('/remind\nкаждый день в 09:30 дать витамин Д малому\nкаждый день в 18:00 проверить фильтр')
    update = SimpleNamespace(message=message, effective_message=message, effective_chat=message.chat,
                             effective_user=SimpleNamespace(id=456, username='test', first_name='T', last_name='U'))
    await env.m.remind_command(update, env.context)
    assert [r['text'] for r in rows(env)] == ['дать витамин Д малому', 'проверить фильтр']
