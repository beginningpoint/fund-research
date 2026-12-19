// Demo only: replace with backend authentication before using real credentials.
export type DemoRole = 'researcher' | 'admin';
export interface DemoUser {
  username: string;
  displayName: string;
  role: DemoRole;
}

export const DEMO_PASSWORD = 'FundDemo123!';
export const SESSION_KEY = 'fund-research-workbench.demo-session';
export const demoAccounts: readonly DemoUser[] = [
  { username: 'researcher', displayName: '投研人员', role: 'researcher' },
  { username: 'admin', displayName: '管理员', role: 'admin' },
];

export function authenticateDemoUser(username: string, password: string): DemoUser | null {
  if (password !== DEMO_PASSWORD) return null;
  const account = demoAccounts.find((item) => item.username === username.trim());
  return account ? { ...account } : null;
}

// This shortcut is deliberately limited to the existing local demo session.
// A real authentication integration must use server-authorized role changes.
export function resolveDemoRole(currentUser: DemoUser | null, role: DemoRole): DemoUser | null {
  if (!currentUser) return null;
  const account = demoAccounts.find((item) => item.role === role);
  return account ? { ...account } : null;
}

export function serializeDemoUser(user: DemoUser): string {
  // No password or token is stored in this local demo session.
  return JSON.stringify({ version: 1, username: user.username });
}

export function restoreDemoUser(value: string | null): DemoUser | null {
  if (!value) return null;
  try {
    const parsed: unknown = JSON.parse(value);
    if (typeof parsed !== 'object' || parsed === null ||
      !('version' in parsed) || parsed.version !== 1 || !('username' in parsed)) return null;
    const account = demoAccounts.find((item) => item.username === parsed.username);
    return account ? { ...account } : null;
  } catch {
    return null;
  }
}

export function getLoginDestination(from: unknown): string {
  if (typeof from !== 'string' || !from.startsWith('/') || from.startsWith('//')) return '/';
  try {
    const base = 'https://fund-research.invalid';
    const target = new URL(from, base);
    if (target.origin !== base || target.pathname === '/login' || target.pathname.startsWith('/login/')) return '/';
    return target.pathname + target.search + target.hash;
  } catch {
    return '/';
  }
}
