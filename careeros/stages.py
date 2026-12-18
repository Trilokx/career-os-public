"""Application stages: which steps are allowed and how a step is recorded. Shared by the API, the board and the mail scan."""
from __future__ import annotations

from psycopg.types.json import Jsonb

STAGES = ('interested', 'preparing', 'ready', 'submitted', 'in_process', 'offer', 'accepted', 'rejected', 'withdrawn', 'closed')
TRANSITIONS = {
    'interested': {'preparing', 'withdrawn', 'closed'},
    'preparing': {'ready', 'interested', 'withdrawn', 'closed'},
    'ready': {'submitted', 'preparing', 'withdrawn', 'closed'},
    'submitted': {'in_process', 'rejected', 'withdrawn', 'closed'},
    'in_process': {'offer', 'rejected', 'withdrawn'},
    'offer': {'accepted', 'rejected', 'withdrawn'},
    'accepted': set(), 'rejected': set(), 'withdrawn': {'interested'}, 'closed': {'interested'},
}
FORWARD = ['interested', 'preparing', 'ready', 'submitted', 'in_process']


class StageError(ValueError):
    pass


def stage_path(current: str, target: str) -> list[str]:
    """The stages to walk from current to target: forward one step at a time, or one allowed step back."""
    if current == target:
        return []
    if target in TRANSITIONS[current]:
        return [target]
    if current in FORWARD and target in FORWARD and FORWARD.index(target) > FORWARD.index(current):
        return FORWARD[FORWARD.index(current) + 1:FORWARD.index(target) + 1]
    # A rejection or offer can follow any step on the way there (a mail may beat your own bookkeeping).
    if current in FORWARD and target in ('rejected', 'offer'):
        before = 'submitted' if target == 'rejected' else 'in_process'
        if FORWARD.index(current) < FORWARD.index(before):
            return [*FORWARD[FORWARD.index(current) + 1:FORWARD.index(before) + 1], target]
    raise StageError(f'Van {current} naar {target} kan niet.')


def set_stage(c, a: dict, to: str, note: str | None, *, actor: str = 'user', kind: str = 'stage_changed', data: dict | None = None) -> dict:
    updated = c.execute('''update cos.applications set stage = %s,
                             submitted_at = case when %s = 'submitted' then coalesce(submitted_at, now()) else submitted_at end,
                             closed_reason = case when %s in ('rejected', 'withdrawn', 'closed') then coalesce(%s, closed_reason) else closed_reason end
                           where id = %s returning *''', (to, to, to, note, a['id'])).fetchone()
    c.execute('insert into cos.events (opportunity_id, application_id, kind, actor, summary, data) values (%s, %s, %s, %s, %s, %s)',
              (a['opportunity_id'], a['id'], kind, actor, f"{a['stage']} → {to}",
               Jsonb({'from': a['stage'], 'to': to, 'note': note, **(data or {})})))
    if to == 'submitted':
        # What was ready when you sent it becomes 'sent'; the revision history keeps exactly that version.
        c.execute("update cos.documents set status = 'sent', updated_at = now() where application_id = %s and status in ('draft', 'approved')",
                  (a['id'],))
    return updated


def walk(c, a: dict, target: str, note: str | None, **kwargs) -> dict:
    """Take every step from the current stage to target, each one on the timeline."""
    for step in stage_path(a['stage'], target):
        a = set_stage(c, a, step, note, **kwargs)
    return a
