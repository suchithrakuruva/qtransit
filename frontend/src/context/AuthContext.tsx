import React, { createContext, useContext, useEffect, useState } from "react";
import apiClient from "../api/client";
import type { User } from "../types";

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  login: (username: string, password: string) => Promise<User>;
  verifyOtpLogin: (identifier: string, otpCode: string) => Promise<User>;
  register: (payload: {
    username: string;
    email: string;
    full_name: string;
    password: string;
    role: string;
  }) => Promise<User>;
  setSessionFromToken: (token: string, user: User) => void;
  logout: () => void;
  hasRole: (...roles: User["role"][]) => boolean;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const token = localStorage.getItem("qtransit_token");
    if (!token) {
      setLoading(false);
      return;
    }
    apiClient
      .get<User>("/auth/me")
      .then((res) => setUser(res.data))
      .catch(() => localStorage.removeItem("qtransit_token"))
      .finally(() => setLoading(false));
  }, []);

  const setSessionFromToken = (token: string, nextUser: User) => {
    localStorage.setItem("qtransit_token", token);
    setUser(nextUser);
  };

  const login = async (username: string, password: string): Promise<User> => {
    const res = await apiClient.post<{ access_token: string; user: User }>("/auth/login", {
      username,
      password,
    });
    setSessionFromToken(res.data.access_token, res.data.user);
    return res.data.user;
  };

  const verifyOtpLogin = async (identifier: string, otp_code: string): Promise<User> => {
    const res = await apiClient.post<{ access_token: string; user: User }>("/auth/otp/verify", {
      identifier,
      otp_code,
      purpose: "login",
    });
    setSessionFromToken(res.data.access_token, res.data.user);
    return res.data.user;
  };

  const register = async (payload: {
    username: string;
    email: string;
    full_name: string;
    password: string;
    role: string;
  }): Promise<User> => {
    const res = await apiClient.post<{ access_token: string; user: User }>("/auth/register", payload);
    setSessionFromToken(res.data.access_token, res.data.user);
    return res.data.user;
  };

  const logout = () => {
    localStorage.removeItem("qtransit_token");
    setUser(null);
  };

  const hasRole = (...roles: User["role"][]) => Boolean(user && roles.includes(user.role));

  return (
    <AuthContext.Provider
      value={{ user, loading, login, verifyOtpLogin, register, setSessionFromToken, logout, hasRole }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
