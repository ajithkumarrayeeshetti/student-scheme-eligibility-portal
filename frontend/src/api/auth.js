import { axiosInstance } from "./axiosInstance";

export const authApi = {
  register: (payload) => axiosInstance.post("/api/auth/register", payload),
  login: (payload) => axiosInstance.post("/api/auth/login", payload),
  verifyEmail: (token) => axiosInstance.post("/api/auth/verify-email", { token }),
  resendVerification: (email) => axiosInstance.post("/api/auth/resend-verification", { email }),
  forgotPassword: (email) => axiosInstance.post("/api/auth/forgot-password", { email }),
  resetPassword: (token, new_password) => axiosInstance.post("/api/auth/reset-password", { token, new_password }),
  refresh: (refresh_token) => axiosInstance.post("/api/auth/refresh", { refresh_token }),
};
