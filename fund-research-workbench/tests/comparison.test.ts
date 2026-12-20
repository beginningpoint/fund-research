import assert from 'node:assert/strict';
import { test } from 'node:test';
import { addComparison, canCompare, type ComparisonFund } from '../src/comparison/selection.ts';
const fund = (id: string): ComparisonFund => ({ fund_id: id, fund_code: `code-${id}`, fund_name: '测试基金' });
test('selection deduplicates stable IDs while allowing identical display names', () => {
  const one = addComparison([], fund('a'));
  assert.equal(addComparison(one, fund('a')), one);
  assert.equal(addComparison(one, fund('b')).length, 2);
});
test('one selected fund is allowed but comparison requires two to four', () => {
  let items: ComparisonFund[] = [];
  assert.equal(canCompare(items), false);
  for (let i = 1; i <= 4; i++) { items = addComparison(items, fund(String(i))); assert.equal(canCompare(items), i >= 2); }
  assert.throws(() => addComparison(items, fund('5')), /最多选择4只/);
  assert.equal(addComparison(items, fund('1')).length, 4);
  const removed = items.filter((f) => f.fund_id !== '2');
  assert.equal(addComparison(removed, fund('5')).length, 4);
  assert.equal(canCompare([fund('a'), fund('a')]), false);
});
test('missing identity cannot become a comparison object', () => {
  assert.throws(() => addComparison([], { ...fund('a'), fund_id: ' ' }));
  assert.throws(() => addComparison([], { ...fund('a'), fund_name: '' }));
});
