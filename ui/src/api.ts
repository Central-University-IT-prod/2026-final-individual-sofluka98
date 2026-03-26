import { useQuery } from "@tanstack/react-query"

const BASE = window.location.origin

function token() {
  return localStorage.getItem("token")
}

export async function api<T>(path: string, opts?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    ...opts,
    headers: { Authorization: `Bearer ${token()}`, ...opts?.headers },
  })
  if (res.status === 401) {
    localStorage.removeItem("token")
    window.location.hash = ""
    window.location.reload()
    throw new Error("Unauthorized")
  }
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

/* ---------- Types ---------- */

export interface Experiment {
  id: string
  name: string
  feature_name: string
  state: string
  fraction: number
  owner_email: string | null
  outcome: string | null
}

export interface VariantMetric {
  value: number
  confidence_interval: [number, number]
  p_value: number
  statistical_significance: string
}

export interface ReportVariant {
  id: string
  value: string
  users: number
  metrics: Record<string, VariantMetric>
}

export interface TrafficSkew {
  variant_id: string
  expected: number
  actual: number
}

export interface Report {
  experiment_id: string
  state: string
  outcome: string | null
  justification: string | null
  variants: ReportVariant[]
  data_quality: {
    total_events: number
    exposures: number
    attribution_rate: number
    traffic_skew: TrafficSkew[]
  }
  available_segments?: string[]
}

/* ---------- Hooks ---------- */

export function useExperiments() {
  return useQuery<Experiment[]>({
    queryKey: ["experiments"],
    queryFn: () => api("/experiments"),
  })
}

export function useReport(id: string, params: Record<string, string>) {
  const qs = new URLSearchParams(params).toString()
  return useQuery<Report>({
    queryKey: ["report", id, params],
    queryFn: () => api(`/report/${id}${qs ? "?" + qs : ""}`),
  })
}
