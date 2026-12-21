import assert from 'node:assert/strict';
import { test } from 'node:test';
import { distributionSeries, benchmarkSeries, percentValue } from '../src/utils/dashboardCharts.ts';
test('distribution keeps real zero counts and rejects incomplete or inconsistent totals', () => {
  const rows = [{ asset_type: 'bond', fund_count: 3, weight: '1.000000' }, { asset_type: 'equity', fund_count: 0, weight: '0.000000' }];
  assert.equal(distributionSeries(rows, 3).items.length, 2);
  assert.equal(distributionSeries(rows, 4).items.length, 0);
  assert.equal(distributionSeries([{ ...rows[0], fund_count: null }]).items.length, 0);
  assert.equal(distributionSeries([rows[0], rows[0]]).items.length, 0);
  assert.equal(distributionSeries([], 0).items.length, 0);
});
test('chart ratios convert to percentages while missing values remain absent', () => {
  assert.equal(percentValue('0'), 0); assert.equal(percentValue('-0.012345'), -1.2345);
  for (const value of [null, undefined, '', 'bad', 'Infinity']) assert.equal(percentValue(value), null);
});
test('benchmark bars require a stable ID, name, date and real return', () => {
  const base = { benchmark_id: 'test', name: '测试基准', date: '2026-01-01', close: '1000.0000', daily_return: '0.000000' };
  assert.equal(benchmarkSeries([base])[0].value, 0);
  assert.equal(benchmarkSeries([{ ...base, daily_return: null }]).length, 0);
  assert.equal(benchmarkSeries([{ ...base, date: null }]).length, 0);
});
