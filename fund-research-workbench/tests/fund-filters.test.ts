import assert from 'node:assert/strict';
import { test } from 'node:test';
import { buildFundFilters, formatFundNumber } from '../src/utils/fundFilters.ts';

test('financial units retain zeros, negative returns and decimal precision', () => {
  const allowed = new Set(['min_size_cny', 'min_return_1y', 'max_management_fee_rate']);
  assert.deepEqual(buildFundFilters({ min_size_cny: '0.12345678', min_return_1y: '-2.35', max_management_fee_rate: '0' }, allowed), {
    min_size_cny: '12345678.00', min_return_1y: '-0.023500', max_management_fee_rate: '0.000000',
  });
});
test('unsupported and empty filters never reach backend; false is preserved', () => {
  assert.deepEqual(buildFundFilters({ keyword: '  ', risk_level: 'R5', in_library: 'no' }, new Set(['keyword', 'in_library'])), { in_library: false });
  assert.deepEqual(buildFundFilters({ in_library: false }, new Set(['in_library'])), { in_library: false });
  assert.deepEqual(buildFundFilters({ keyword: '  基金  ' }, new Set(['keyword'])), { keyword: '基金' });
});
test('invalid ranges and negative magnitudes are rejected', () => {
  for (const values of [{ min_size_cny: '10', max_size_cny: '2' }, { max_drawdown: '-1' }, { max_drawdown: '101' }, { min_age_years: '1.5' }, { min_size_cny: 'NaN' }]) {
    assert.throws(() => buildFundFilters(values, new Set(Object.keys(values))));
  }
});
test('missing or malformed numbers stay missing; real zero stays visible', () => {
  for (const value of [null, undefined, '', 'bad', 'Infinity']) assert.equal(formatFundNumber(value), '—');
  assert.equal(formatFundNumber('0.000000'), '0.00%');
  assert.equal(formatFundNumber('-0.0235'), '-2.35%');
  assert.equal(formatFundNumber('123456789.12', 'size'), '1.23');
  assert.equal(formatFundNumber('1.23456', 'nav'), '1.2346');
});
