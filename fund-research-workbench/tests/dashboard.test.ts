import assert from 'node:assert/strict';
import { test } from 'node:test';
import { businessTime, groupLatestAlerts, showCount } from '../src/utils/dashboard.ts';
test('dashboard numbers distinguish actual zero from unavailable and invalid counts', () => {
  assert.equal(showCount(0), '0'); assert.equal(showCount(123), '123');
  for (const value of [null, undefined, '0', -1, 1.5, Infinity, NaN]) assert.equal(showCount(value), '—');
});
test('latest alerts group by fund ID, deduplicate alert IDs and preserve all risk reasons', () => {
  const first = { alert_id: 'a', fund_id: 'f1', fund_name: '测试基金', reason: '测试原因A', triggered_at: '2026-01-01T00:00:00Z' };
  const groups = groupLatestAlerts([first, first, { ...first, alert_id: 'b', reason: '测试原因B', triggered_at: '2026-01-03T00:00:00Z' }, { ...first, alert_id: 'c', fund_id: 'f2', triggered_at: '2026-01-02T00:00:00Z' }]);
  assert.equal(groups.length, 2); assert.equal(groups[0].fund_id, 'f1'); assert.equal(groups[0].alerts.length, 2); assert.equal(groups[0].alerts[0].alert_id, 'b');
});
test('business time uses Shanghai timezone and unknown dates remain missing', () => {
  assert.match(businessTime('2026-01-01T00:00:00Z'), /08:00:00/);
  assert.equal(businessTime(null), '—'); assert.equal(businessTime('bad'), '—');
});
