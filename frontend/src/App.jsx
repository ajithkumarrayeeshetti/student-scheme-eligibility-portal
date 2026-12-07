import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { AuthProvider } from "@/context/AuthContext";
import { ToastProvider } from "@/context/ToastContext";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { StudentLayout } from "@/components/StudentLayout";

import Login from "@/pages/Login";
import Register from "@/pages/Register";
import ForgotPassword from "@/pages/ForgotPassword";
import ResetPassword from "@/pages/ResetPassword";
import VerifyEmail from "@/pages/VerifyEmail";
import NotFound from "@/pages/NotFound";

import Dashboard from "@/pages/student/Dashboard";
import ProfileForm from "@/pages/student/ProfileForm";
import SchemeDetail from "@/pages/student/SchemeDetail";
import SavedSchemes from "@/pages/student/SavedSchemes";

/**
 * NOTE: this app is student-only. The admin console used to live under
 * /admin/* in this same codebase but has been split out into its own
 * standalone repo/deployment (scheme-portal-admin/) — see that project's
 * README for why (independent deploys, no shared code, own Vercel project).
 * There is intentionally no /admin route here anymore.
 */
export default function App() {
  return (
    <BrowserRouter>
      <ToastProvider>
        <AuthProvider>
          <Routes>
            <Route path="/" element={<Navigate to="/dashboard" replace />} />

            <Route path="/login" element={<Login />} />
            <Route path="/register" element={<Register />} />
            <Route path="/forgot-password" element={<ForgotPassword />} />
            <Route path="/reset-password" element={<ResetPassword />} />
            <Route path="/verify-email" element={<VerifyEmail />} />

            <Route
              element={
                <ProtectedRoute role="student">
                  <StudentLayout />
                </ProtectedRoute>
              }
            >
              <Route path="/dashboard" element={<Dashboard />} />
              <Route path="/profile" element={<ProfileForm />} />
              <Route path="/saved" element={<SavedSchemes />} />
              <Route path="/schemes/:id" element={<SchemeDetail />} />
            </Route>

            <Route path="*" element={<NotFound />} />
          </Routes>
        </AuthProvider>
      </ToastProvider>
    </BrowserRouter>
  );
}
