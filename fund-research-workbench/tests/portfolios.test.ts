import assert from 'node:assert/strict';
import { test } from 'node:test';
import { savePortfolio, readPortfolios } from '../src/utils/researchPortfolios.ts';
const storage = () => { const map = new Map<string, string>(); return { getItem: (key: string) => map.get(key) || null, setItem: (key: string, value: string) => { map.set(key, value); }, removeItem: (key: string) => { map.delete(key); } }; };
const draft = () => ({ name: '测试组合', description: '', scope: 'selected' as const, query: {}, data_date: null, snapshot_id: null,
  members: [{ fund_id: 'test-id', fund_code: 'TEST', fund_name: '测试对象' }] });
test('multiple portfolios persist separately by account and survive rereading', () => {
  const store = storage();
  savePortfolio(store, 'researcher', draft());
  savePortfolio(store, 'researcher', { ...draft(), name: '第二个组合' });
  assert.equal(readPortfolios(store, 'researcher').length, 2);
  assert.equal(readPortfolios(store, 'admin').length, 0);
});
test('portfolio members deduplicate and are not limited to four comparison objects', () => {
  const store = storage(); const member = draft().members[0];
  const saved = savePortfolio(store, 'a', { ...draft(), members: [...Array.from({ length: 6 }, (_, i) => ({ ...member, fund_id: String(i) })), { ...member, fund_id: '0' }] });
  assert.equal(saved.members.length, 6);
});
test('empty portfolios, duplicate names and persistence failures cannot report success', () => {
  const store = storage();
  assert.throws(() => savePortfolio(store, 'a', { ...draft(), members: [] }));
  savePortfolio(store, 'a', draft());
  assert.throws(() => savePortfolio(store, 'a', { ...draft(), name: ' 测试组合 ' }));
  assert.throws(() => savePortfolio({ ...store, setItem: () => { throw new Error('quota'); } }, 'b', draft()));
  assert.equal(readPortfolios(store, 'b').length, 0);
});
test('corrupt stored records are preserved instead of silently replaced', () => {
  const store = storage(); const key = 'fund-research.portfolios.v1:a'; store.setItem(key, '{broken');
  assert.throws(() => savePortfolio(store, 'a', draft())); assert.equal(store.getItem(key), '{broken');
});
