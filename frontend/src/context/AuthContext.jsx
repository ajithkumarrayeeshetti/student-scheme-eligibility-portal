import { createContext, useContext, useEffect, useState, useCallback } from "react";
import { authApi } from "@/api/auth";
import { studentsApi } from "@/api/students";
import {
  getAccessToken,
  getRefreshToken,
  getRole,
  setAccessToken,
  setRefreshToken,
  setRole,
  clearSession,
} from "@/api/tokenStore";
import { getErrorMessage } from "@/api/axiosInstance";

const AuthContext = createContext(null);

/**
 * Decodes a JWT payload without verifying the signature — fine here since
 * we only read non-sensitive claims (role) for UI gating; the backend is
 * the actual source of truth/enforcement for every protected request.
 */
function decodeJwtPayload(token) {
  try {
    const base64 = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
    return JSON.parse(atob(base64));
  } catch {
    return null;
  }
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [role, setRoleState] = useState(null);
  const [loading, setLoading] = useState(true);

  const logout = useCallback(() => {
    clearSession();
    setUser(null);
    setRoleState(null);
  }, []);

  const loadStudentProfile = useCallback(async () => {
    const { data } = await studentsApi.getMe();
    setUser(data);
    return data;
  }, []);

  useEffect(() => {
    async function bootstrap() {
      const refreshToken = getRefreshToken();
      const storedRole = getRole();

      if (!refreshToken) {
        setLoading(false);
        return;
      }

      try {
        const { data } = await authApi.refresh(refreshToken);
        setAccessToken(data.access_token);
        setRoleState(storedRole);

        if (storedRole === "student") {
          await loadStudentProfile();
        }
      } catch {
        clearSession();
      } finally {
        setLoading(false);
      }
    }
    bootstrap();

    const onForceLogout = () => logout();
    window.addEventListener("auth:logout", onForceLogout);
    return () => window.removeEventListener("auth:logout", onForceLogout);
  }, [loadStudentProfile, logout]);

  const loginStudent = useCallback(
    async (email, password) => {
      const { data } = await authApi.login({ email, password });
      setAccessToken(data.access_token);
      setRefreshToken(data.refresh_token);
      setRole(data.role);
      setRoleState(data.role);
      await loadStudentProfile();
      return data;
    },
    [loadStudentProfile]
  );

  const register = useCallback(async (payload) => {
    const { data } = await authApi.register(payload);
    return data;
  }, []);

  const refreshProfile = useCallback(async () => {
    if (role === "student") return loadStudentProfile();
  }, [role, loadStudentProfile]);

  const value = {
    user,
    role,
    loading,
    isAuthenticated: !!getAccessToken() || !!getRefreshToken(),
    loginStudent,
    register,
    logout,
    refreshProfile,
    getErrorMessage,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within an AuthProvider");
  return ctx;
}
