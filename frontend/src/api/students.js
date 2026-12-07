import { axiosInstance } from "./axiosInstance";

export const studentsApi = {
  getMe: () => axiosInstance.get("/api/students/me"),
  createProfile: (payload) => axiosInstance.put("/api/students/me/profile", payload),
  updateProfile: (payload) => axiosInstance.patch("/api/students/me/profile", payload),
  deleteAccount: () => axiosInstance.delete("/api/students/me"),
  downloadReport: (format = "pdf", includePartial = false) =>
    axiosInstance.get("/api/students/me/report", {
      params: { format, include_partial: includePartial },
      responseType: "blob",
    }),
};
