import assert from 'node:assert/strict';
import { test } from 'node:test';
import { resolveResearchDataState } from '../src/utils/researchDataState.ts';
test('empty conclusions require a successful completed query', () => {
  assert.equal(resolveResearchDataState({ empty: 'holdings' }), 'pending');
  assert.equal(resolveResearchDataState({ loaded: true, empty: 'holdings' }), 'empty_holdings');
  assert.equal(resolveResearchDataState({ loaded: true, empty: 'announcements' }), 'empty_announcements');
});
test('loading and errors take priority over empty data and stale results', () => {
  assert.equal(resolveResearchDataState({ loading: true, loaded: true, empty: 'holdings' }), 'loading');
  assert.equal(resolveResearchDataState({ error: true, loaded: true, empty: 'announcements' }), 'error');
});
test('insufficient history, missing benchmark and unsupported products stay distinct', () => {
  assert.equal(resolveResearchDataState({ loaded: true, insufficient: true }), 'insufficient');
  assert.equal(resolveResearchDataState({ loaded: true, missingBenchmark: true }), 'missing_benchmark');
  assert.equal(resolveResearchDataState({ supported: false }), 'unsupported');
  assert.equal(resolveResearchDataState({ loaded: true }), 'ready');
  assert.equal(resolveResearchDataState({ loaded: true, notDisclosed: true, empty: 'holdings' }), 'not_disclosed');
});
