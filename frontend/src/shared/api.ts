import { useQuery } from "@tanstack/react-query";
import axios from "axios";

const api = axios.create({ baseURL: "/api", withCredentials: true });

function cookie(name: string) {
  const prefix = `${encodeURIComponent(name)}=`;
  const item = document.cookie
    .split("; ")
    .find((value) => value.startsWith(prefix));
  return item ? decodeURIComponent(item.slice(prefix.length)) : null;
}

api.interceptors.request.use((config) => {
  if (
    !["get", "head", "options"].includes((config.method || "get").toLowerCase())
  ) {
    const csrfToken = cookie("csrf_token");
    if (csrfToken) config.headers["X-CSRF-Token"] = csrfToken;
  }
  return config;
});

export function errorMessage(err: any) {
  return (
    err.response?.data?.error?.message ||
    err.response?.data?.msg ||
    "Something went wrong. Try again."
  );
}

export function photoUrl(photo?: string | null) {
  if (!photo) return null;
  return photo.startsWith("http") ? photo : `/uploads/${photo}`;
}

export function toFormData(data: Record<string, unknown>, photo?: File | null) {
  const formData = new FormData();
  formData.append("data", JSON.stringify(data));
  if (photo) formData.append("photo", photo);
  return formData;
}

export function useOptions() {
  const { data } = useQuery({
    queryKey: ["options"],
    queryFn: async () => (await api.get("/options")).data,
    staleTime: Infinity,
  });
  return data;
}

export default api;
