import { useState } from "react"
import { useReport } from "../api"
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  Cell,
} from "recharts"

const COLORS = ["#3b82f6", "#10b981", "#f59e0b", "#ef4444", "#8b5cf6"]

function Stat({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="rounded-lg border bg-white p-4 shadow-sm">
      <p className="text-xs text-gray-500">{label}</p>
      <p className="mt-1 text-lg font-semibold">{value}</p>
    </div>
  )
}

export default function Report({ id }: { id: string }) {
  const [fromTs, setFromTs] = useState("")
  const [toTs, setToTs] = useState("")
  const [segmentBy, setSegmentBy] = useState("")
  const [segmentValue, setSegmentValue] = useState("")
  const [tab, setTab] = useState<"metrics" | "quality">("metrics")

  const params: Record<string, string> = {}
  if (fromTs) params.from_ts = fromTs
  if (toTs) params.to_ts = toTs
  if (segmentBy) params.segment_by = segmentBy
  if (segmentValue) params.segment_value = segmentValue

  const { data, isLoading, error } = useReport(id, params)

  const metricKeys = data?.variants[0]
    ? Object.keys(data.variants[0].metrics)
    : []

  return (
    <div className="mx-auto max-w-5xl p-6">
      {/* Nav */}
      <div className="mb-4 flex items-center gap-4">
        <button
          onClick={() => (window.location.hash = "#/")}
          className="text-sm text-blue-600 hover:underline"
        >
          &larr; Назад
        </button>
        <h1 className="text-xl font-semibold">Отчёт</h1>
        {data && (
          <span className="rounded-full bg-gray-100 px-2 py-0.5 text-xs font-medium">
            {data.state}
          </span>
        )}
      </div>

      {data?.outcome && (
        <p className="mb-4 text-sm text-gray-600">
          <strong>Исход:</strong> {data.outcome}
          {data.justification && <> — {data.justification}</>}
        </p>
      )}

      {/* Filters */}
      <div className="no-print mb-4 flex flex-wrap gap-3 text-sm">
        <input
          type="datetime-local"
          value={fromTs}
          onChange={(e) => setFromTs(e.target.value)}
          className="rounded border px-2 py-1"
          placeholder="С"
        />
        <input
          type="datetime-local"
          value={toTs}
          onChange={(e) => setToTs(e.target.value)}
          className="rounded border px-2 py-1"
          placeholder="По"
        />
        <input
          value={segmentBy}
          onChange={(e) => {
            setSegmentBy(e.target.value)
            setSegmentValue("")
          }}
          className="rounded border px-2 py-1"
          placeholder="Сегмент (поле)"
        />
        {data?.available_segments && data.available_segments.length > 0 && (
          <select
            value={segmentValue}
            onChange={(e) => setSegmentValue(e.target.value)}
            className="rounded border px-2 py-1"
          >
            <option value="">Все</option>
            {data.available_segments.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        )}
        <div className="ml-auto flex gap-2">
          <button
            onClick={() => {
              const qs = new URLSearchParams(params).toString()
              window.open(
                `/report/${id}/csv${qs ? "?" + qs : ""}`,
                "_blank",
              )
            }}
            className="rounded bg-gray-100 px-3 py-1 hover:bg-gray-200"
          >
            CSV
          </button>
          <button
            onClick={() => window.print()}
            className="rounded bg-gray-100 px-3 py-1 hover:bg-gray-200"
          >
            Печать
          </button>
          <button
            onClick={() => navigator.clipboard.writeText(window.location.href)}
            className="rounded bg-gray-100 px-3 py-1 hover:bg-gray-200"
          >
            Ссылка
          </button>
        </div>
      </div>

      {/* Tabs */}
      <div className="no-print mb-4 flex gap-2 border-b">
        {(["metrics", "quality"] as const).map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={`px-3 py-2 text-sm font-medium ${tab === t ? "border-b-2 border-blue-600 text-blue-600" : "text-gray-500 hover:text-gray-700"}`}
          >
            {t === "metrics" ? "Метрики" : "Качество данных"}
          </button>
        ))}
      </div>

      {isLoading && <p className="text-gray-500">Загрузка...</p>}
      {error && <p className="text-red-600">{String(error)}</p>}

      {data && tab === "metrics" && (
        <>
          {/* Metrics table */}
          <div className="overflow-x-auto rounded-lg border bg-white shadow-sm">
            <table className="w-full text-left text-sm">
              <thead className="border-b bg-gray-50">
                <tr>
                  <th className="px-4 py-3 font-medium">Вариант</th>
                  <th className="px-4 py-3 font-medium">Пользователи</th>
                  {metricKeys.map((k) => (
                    <th key={k} className="px-4 py-3 font-medium">
                      {k}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {data.variants.map((v) => (
                  <tr key={v.id} className="border-b">
                    <td className="px-4 py-3 font-medium">{v.value}</td>
                    <td className="px-4 py-3">{v.users}</td>
                    {metricKeys.map((k) => {
                      const m = v.metrics[k]
                      return (
                        <td key={k} className="px-4 py-3">
                          {m ? (
                            <span title={`CI: [${m.confidence_interval[0]?.toFixed(2)}, ${m.confidence_interval[1]?.toFixed(2)}] p=${m.p_value}`}>
                              {typeof m.value === "number"
                                ? m.value.toFixed(4)
                                : m.value}
                            </span>
                          ) : (
                            "—"
                          )}
                        </td>
                      )
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Variant comparison chart */}
          {metricKeys.length > 0 && (
            <div className="mt-6 rounded-lg border bg-white p-4 shadow-sm">
              <h3 className="mb-2 text-sm font-medium">
                Сравнение вариантов: {metricKeys[0]}
              </h3>
              <ResponsiveContainer width="100%" height={200}>
                <BarChart
                  data={data.variants.map((v) => ({
                    name: v.value,
                    value: v.metrics[metricKeys[0]]?.value ?? 0,
                  }))}
                >
                  <XAxis dataKey="name" />
                  <YAxis />
                  <Tooltip />
                  <Bar dataKey="value">
                    {data.variants.map((_, i) => (
                      <Cell
                        key={i}
                        fill={COLORS[i % COLORS.length]}
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </>
      )}

      {data && tab === "quality" && (
        <>
          <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
            <Stat
              label="Всего событий"
              value={data.data_quality.total_events}
            />
            <Stat
              label="Экспозиции"
              value={data.data_quality.exposures}
            />
            <Stat
              label="Доля атрибуции"
              value={`${(data.data_quality.attribution_rate * 100).toFixed(1)}%`}
            />
            <Stat
              label="Вариантов"
              value={data.variants.length}
            />
          </div>

          {/* Traffic skew */}
          {data.data_quality.traffic_skew.length > 0 && (
            <div className="mt-6 rounded-lg border bg-white p-4 shadow-sm">
              <h3 className="mb-3 text-sm font-medium">
                Перекос трафика (ожидаемый vs фактический)
              </h3>
              <div className="space-y-2">
                {data.data_quality.traffic_skew.map((s) => {
                  const variant = data.variants.find(
                    (v) => v.id === s.variant_id,
                  )
                  return (
                    <div key={s.variant_id} className="text-sm">
                      <div className="mb-1 flex justify-between">
                        <span>{variant?.value ?? s.variant_id}</span>
                        <span className="text-gray-500">
                          ожид. {(s.expected * 100).toFixed(0)}% / факт.{" "}
                          {(s.actual * 100).toFixed(1)}%
                        </span>
                      </div>
                      <div className="flex h-2 overflow-hidden rounded bg-gray-100">
                        <div
                          className="bg-blue-400"
                          style={{ width: `${s.actual * 100}%` }}
                        />
                      </div>
                    </div>
                  )
                })}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  )
}
