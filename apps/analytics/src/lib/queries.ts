import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { session } from "@lsk/ui";
import { apiFetch, query } from "./api";
import type { Dashboard, Dataset, DatasetDetail, Job, ModelInfo, Page, Prediction } from "./types";

export function useDatasets() {
  return useQuery({ queryKey: ["datasets"], queryFn: () => apiFetch<{ items: Dataset[] }>("/v2/datasets") });
}

export function useDataset(name: string) {
  return useQuery({
    queryKey: ["datasets", "detail", name],
    queryFn: () => apiFetch<DatasetDetail>(`/v2/datasets/${encodeURIComponent(name)}`),
    enabled: name.length > 0,
  });
}

export function useModels() {
  return useQuery({ queryKey: ["models"], queryFn: () => apiFetch<{ items: ModelInfo[] }>("/v2/models") });
}

export function useDashboard() {
  return useQuery({ queryKey: ["dashboard"], queryFn: () => apiFetch<Dashboard>("/v2/dashboard") });
}

export function useJobs(page: number) {
  return useQuery({
    queryKey: ["jobs", page],
    queryFn: () => apiFetch<Page<Job>>(`/v2/jobs${query({ page, page_size: 25 })}`),
    placeholderData: keepPreviousData,
  });
}

export function usePredictions() {
  return useQuery({ queryKey: ["predictions"], queryFn: () => apiFetch<Page<Prediction>>("/v2/predictions?page_size=25") });
}

export function useQueryRun() {
  return useMutation({
    mutationFn: (body: object) => apiFetch<{ rows: Record<string, unknown>[]; matched_rows: number }>("/v2/queries", { method: "POST", body }),
  });
}

export function usePredict(path: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: object) => apiFetch<Record<string, unknown>>(`/v2/predictions/${path}`, { method: "POST", body }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["predictions"] }),
  });
}

export function useForecast(sku: string, weeks: number) {
  return useQuery({
    queryKey: ["forecast", sku, weeks],
    queryFn: () => apiFetch<{ sku: string; weeks: string[]; forecast: number[]; history_last_four_weeks: number[] }>(
      `/v2/forecasts/inventory/${encodeURIComponent(sku)}?weeks=${weeks}`),
    enabled: sku.length > 0,
  });
}

/** Training and building change every analytics view. */
export function useRunJob(kind: "build" | "train") {
  const client = useQueryClient();
  const path = kind === "build" ? "/v2/pipeline/build" : "/v2/models/train";
  return useMutation({
    mutationFn: () => apiFetch<unknown>(path, { method: "POST" }),
    onSuccess: () => Promise.all(["datasets", "models", "dashboard", "jobs"].map((key) => client.invalidateQueries({ queryKey: [key] }))),
  });
}

export function useUpload() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async ({ name, file, description }: { name: string; file: File; description: string }) => {
      const form = new FormData();
      form.append("file", file);
      form.append("description", description);
      const token = session.token();
      const response = await fetch(`/v2/datasets/${encodeURIComponent(name)}/upload`, {
        method: "POST",
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        body: form,
      });
      const body: unknown = await response.json().catch(() => null);
      if (!response.ok) {
        const detail = (body as { detail?: { message?: string } } | null)?.detail;
        throw new Error(detail?.message ?? "The upload failed.");
      }
      return body;
    },
    onSuccess: () => Promise.all(["datasets", "jobs"].map((key) => client.invalidateQueries({ queryKey: [key] }))),
  });
}
