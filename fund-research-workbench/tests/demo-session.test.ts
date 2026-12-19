import assert from 'node:assert/strict';
import { test } from 'node:test';
import {
  authenticateDemoUser, DEMO_PASSWORD, getLoginDestination, resolveDemoRole, restoreDemoUser, serializeDemoUser,
  type DemoRole,
} from '../src/auth/demoSession.ts';

test('valid accounts receive the expected identity', () => {
  assert.equal(authenticateDemoUser('researcher', DEMO_PASSWORD)?.role, 'researcher');
  assert.equal(authenticateDemoUser(' admin ', DEMO_PASSWORD)?.role, 'admin');
});

test('incorrect passwords and unknown accounts are rejected', () => {
  assert.equal(authenticateDemoUser('researcher', 'wrong'), null);
  assert.equal(authenticateDemoUser('unknown', DEMO_PASSWORD), null);
  assert.equal(authenticateDemoUser('', ''), null);
  assert.equal(authenticateDemoUser('admin', DEMO_PASSWORD + ' '), null);
});

test('switching roles updates the whole identity and persists the chosen account', () => {
  const researcher = authenticateDemoUser('researcher', DEMO_PASSWORD)!;
  const admin = resolveDemoRole(researcher, 'admin')!;
  assert.deepEqual(admin, { username: 'admin', displayName: '管理员', role: 'admin' });
  assert.deepEqual(restoreDemoUser(serializeDemoUser(admin)), admin);
  const switchedBack = resolveDemoRole(admin, 'researcher')!;
  assert.deepEqual(switchedBack, researcher);
  assert.deepEqual(restoreDemoUser(serializeDemoUser(switchedBack)), researcher);
  assert.equal(researcher.role, 'researcher');
});

test('role switching requires a logged-in session and a known role', () => {
  assert.equal(resolveDemoRole(null, 'admin'), null);
  const user = authenticateDemoUser('researcher', DEMO_PASSWORD)!;
  assert.equal(resolveDemoRole(user, 'unknown' as DemoRole), null);
});

test('sessions restore identity without saving the password', () => {
  const user = authenticateDemoUser('researcher', DEMO_PASSWORD)!;
  const stored = serializeDemoUser(user);
  assert.deepEqual(restoreDemoUser(stored), user);
  assert.equal(stored.includes(DEMO_PASSWORD), false);
  assert.deepEqual(Object.keys(JSON.parse(stored)), ['version', 'username']);
});

test('invalid sessions are ignored and stored roles are not trusted', () => {
  for (const value of [null, '', '{broken', 'null', '[]', '{"username":"admin"}', '{"version":1,"username":"unknown"}']) {
    assert.equal(restoreDemoUser(value), null);
  }
  assert.equal(restoreDemoUser('{"version":1,"username":"researcher","role":"admin"}')?.role, 'researcher');
});

test('local return destinations preserve search and hash', () => {
  assert.equal(getLoginDestination('/funds?type=bond#results'), '/funds?type=bond#results');
  assert.equal(getLoginDestination('/audit-logs'), '/audit-logs');
});

test('external destinations and login loops are rejected', () => {
  for (const target of [undefined, null, {}, '//example.com', '/\\example.com', 'https://example.com', 'javascript:alert(1)', '/login', '/login?from=/funds', '/login/']) {
    assert.equal(getLoginDestination(target), '/');
  }
});
