import { createContext, useContext, useState, type ReactNode } from 'react';
import {
  authenticateDemoUser, resolveDemoRole, restoreDemoUser, serializeDemoUser, SESSION_KEY,
  type DemoRole, type DemoUser,
} from './demoSession';

interface AuthContextValue {
  user: DemoUser | null;
  login: (username: string, password: string) => boolean;
  switchRole: (role: DemoRole) => boolean;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

function loadSession(): DemoUser | null {
  try {
    return restoreDemoUser(window.sessionStorage.getItem(SESSION_KEY));
  } catch {
    return null;
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<DemoUser | null>(loadSession);

  function saveSession(nextUser: DemoUser) {
    try {
      window.sessionStorage.setItem(SESSION_KEY, serializeDemoUser(nextUser));
    } catch {
      // Storage restrictions must not prevent an in-memory demo login.
    }
    setUser(nextUser);
  }

  function login(username: string, password: string): boolean {
    const nextUser = authenticateDemoUser(username, password);
    if (!nextUser) return false;
    saveSession(nextUser);
    return true;
  }

  function switchRole(role: DemoRole): boolean {
    const nextUser = resolveDemoRole(user, role);
    if (!nextUser) return false;
    saveSession(nextUser);
    return true;
  }

  function logout() {
    try {
      window.sessionStorage.removeItem(SESSION_KEY);
    } catch {
      // Still clear the in-memory session if browser storage is unavailable.
    }
    setUser(null);
  }

  return <AuthContext.Provider value={{ user, login, switchRole, logout }}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error('useAuth must be used inside AuthProvider');
  return value;
}
