import { axiosInstance } from "./axiosInstance";

export const notificationsApi = {
  list: (params) => axiosInstance.get("/api/notifications", { params }),
  getCount: () => axiosInstance.get("/api/notifications/count"),
  markRead: (id) => axiosInstance.post(`/api/notifications/${id}/read`),
  markAllRead: () => axiosInstance.post("/api/notifications/read-all"),
};
