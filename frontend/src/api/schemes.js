import { axiosInstance } from "./axiosInstance";

export const schemesApi = {
  search: (params) => axiosInstance.get("/api/schemes", { params }),
  getById: (id) => axiosInstance.get(`/api/schemes/${id}`),
  create: (payload) => axiosInstance.post("/api/schemes", payload),
  update: (id, payload) => axiosInstance.put(`/api/schemes/${id}`, payload),
  remove: (id) => axiosInstance.delete(`/api/schemes/${id}`),
  checkEligibility: (id) => axiosInstance.get(`/api/schemes/${id}/eligibility`),
  checkEligibilityAll: (status) =>
    axiosInstance.get("/api/schemes/eligibility/all", { params: status ? { status } : {} }),
};
