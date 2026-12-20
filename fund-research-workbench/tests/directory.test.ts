import assert from 'node:assert/strict';
import { test } from 'node:test';
import { buildDirectoryFilters, relatedFundsUrl } from '../src/utils/directoryFilters.ts';
import { readDirectoryCapabilities, validateDirectoryPage } from '../src/utils/directoryContract.ts';

test('company filters convert units and preserve zero counts', () => {
  const values = { keyword: ' 公司 ', min_size_cny: '1.23', min_manager_count: '0', min_equity_average_return: '-2.35', performance_period: '3y' };
  assert.deepEqual(buildDirectoryFilters('companies', values, new Set(Object.keys(values))), {
    keyword: '公司', min_size_cny: '123000000.00', min_manager_count: '0', min_equity_average_return: '-0.023500', performance_period: '3y',
  });
});
test('manager filters use managed scale and tenure return without mixing company fields', () => {
  const values = { keyword: ' 王 ', min_managed_size_cny: '0.5', min_career_years: '1.5', min_tenure_annualized_return: '0', min_size_cny: '999', education: ' 硕士 ' };
  assert.deepEqual(buildDirectoryFilters('managers', values, new Set(Object.keys(values))), {
    keyword: '王', education: '硕士', min_career_years: '1.500000', min_managed_size_cny: '50000000.00', min_tenure_annualized_return: '0.000000',
  });
});
test('unsupported filters are omitted and invalid ranges/counts rejected', () => {
  assert.deepEqual(buildDirectoryFilters('companies', { keyword: ' ', min_equity_average_return: '9' }, new Set(['keyword'])), {});
  for (const values of [{ min_fund_count: '1.2' }, { min_fund_count: '-1' }, { min_fund_count: '9007199254740992' }, { min_size_cny: 'NaN' }, { min_size_cny: 'Infinity' }, { min_age_years: '2', max_age_years: '1' }]) {
    assert.throws(() => buildDirectoryFilters('companies', values, new Set(Object.keys(values))));
  }
});
test('drilldown keeps opaque stable IDs and never uses names as IDs', () => {
  for (const kind of ['companies', 'managers'] as const) {
    const url = new URL(relatedFundsUrl(kind, 'opaque/&中文+1'), 'http://localhost');
    assert.equal(url.pathname, '/funds');
    assert.equal(url.searchParams.get(kind === 'companies' ? 'company_id' : 'manager_id'), 'opaque/&中文+1');
  }
  assert.throws(() => relatedFundsUrl('companies', ' '));
});
test('capabilities require declared query parameters and keep absent manager interface unavailable', () => {
  const document = { paths: {
    '/api/v1/companies': { get: { parameters: [{ $ref: '#/components/parameters/search' }, { name: 'sort_by', in: 'query', schema: { $ref: '#/components/schemas/sorts' } }, { name: 'private', in: 'header' }] } },
    '/api/v1/funds': { get: { parameters: [{ name: 'company_id', in: 'query' }] } },
  }, components: { parameters: { search: { name: 'keyword', in: 'query' } }, schemas: { sorts: { enum: ['name', 'total_size_cny'] } } } };
  const company = readDirectoryCapabilities(document, 'companies');
  assert.equal(company.available, true); assert.equal(company.fundDrilldown, true);
  assert.deepEqual([...company.parameters], ['keyword', 'sort_by']); assert.deepEqual(company.sorts, ['name', 'total_size_cny']);
  const manager = readDirectoryCapabilities(document, 'managers');
  assert.equal(manager.available, false); assert.equal(manager.fundDrilldown, false); assert.equal(manager.parameters.size, 0);
  assert.throws(() => readDirectoryCapabilities({}, 'companies'));
});
test('pagination rejects missing IDs, duplicate rows and incorrect server pages', () => {
  const page = { items: [{ company_id: 'a', name: '测试公司', total_size_cny: null }], total: 1, page: 1, page_size: 20 };
  assert.equal(validateDirectoryPage(page, 'companies', 1, 20), page);
  assert.throws(() => validateDirectoryPage(page, 'companies', 2, 20));
  assert.throws(() => validateDirectoryPage({ ...page, items: [{ name: '测试公司' }] }, 'companies', 1, 20));
  assert.throws(() => validateDirectoryPage({ ...page, total: 2, items: [...page.items, ...page.items] }, 'companies', 1, 20));
});
