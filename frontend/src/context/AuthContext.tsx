import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import {
  api,
  clearStoredTokens,
  getStoredAccessToken,
  registerSessionExpiredHandler,
  setStoredTokens,
} from '../api';
import type { UserProfile } from '../types';

interface AuthContextValue {
  user: UserProfile | null;
  authChecked: boolean;
  sessionNotice: string | null;
  login: (username: string, password: string) => Promise<UserProfile>;
  logout: () => void;
  hasPermission: (perm: string) => boolean;
}

const AuthContext = createContext<AuthContextValue>({
  user: null,
  authChecked: false,
  sessionNotice: null,
  login: async () => {
    throw new Error('AuthProvider not mounted');
  },
  logout: () => {},
  hasPermission: () => false,
});

export const useAuth = () => useContext(AuthContext);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [authChecked, setAuthChecked] = useState(false);
  const [sessionNotice, setSessionNotice] = useState<string | null>(null);

  useEffect(() => {
    registerSessionExpiredHandler(() => {
      setUser(null);
      setSessionNotice('Your session expired. Please sign in again.');
    });

    const token = getStoredAccessToken();
    if (!token) {
      setAuthChecked(true);
      return;
    }
    api
      .me()
      .then((res) => setUser(res.user))
      .catch(() => {
        clearStoredTokens();
        setUser(null);
      })
      .finally(() => setAuthChecked(true));
  }, []);

  const login = useCallback(async (username: string, password: string) => {
    const res = await api.login(username, password);
    setStoredTokens(res.access_token, res.refresh_token);
    setSessionNotice(null);
    setUser(res.user);
    return res.user;
  }, []);

  const logout = useCallback(() => {
    void api.logout().catch(() => {});
    clearStoredTokens();
    setUser(null);
  }, []);

  const hasPermission = useCallback(
    (perm: string) => Boolean(user && user.permissions.includes(perm)),
    [user]
  );

  return (
    <AuthContext.Provider value={{ user, authChecked, sessionNotice, login, logout, hasPermission }}>
      {children}
    </AuthContext.Provider>
  );
};
