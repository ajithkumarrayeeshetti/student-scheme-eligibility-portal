import { axiosInstance } from "./axiosInstance";

export const searchApi = {
  semantic: (query, top_k = 10) => axiosInstance.post("/api/search/semantic", { query, top_k }),
  personalized: (payload) => axiosInstance.post("/api/search/personalized", payload),
  reindex: () => axiosInstance.post("/api/search/reindex"),
};
