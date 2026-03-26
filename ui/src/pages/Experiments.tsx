import { useExperiments } from "../api"

const STATE_COLORS: Record<string, string> = {
  DRAFT: "bg-gray-100 text-gray-700",
  REVIEW: "bg-yellow-100 text-yellow-800",
  APPROVED: "bg-blue-100 text-blue-700",
  LAUNCHED: "bg-green-100 text-green-800",
  PAUSED: "bg-orange-100 text-orange-800",
  COMPLETED: "bg-purple-100 text-purple-700",
  ARCHIVE: "bg-gray-200 text-gray-500",
  REJECTED: "bg-red-100 text-red-700",
}

export default function Experiments() {
  const { data, isLoading, error } = useExperiments()

  return (
    <div className="mx-auto max-w-5xl p-6">
      <div className="mb-6 flex items-center justify-between">
        <h1 className="text-2xl font-semibold">Эксперименты</h1>
        <button
          onClick={() => {
            localStorage.removeItem("token")
            window.location.reload()
          }}
          className="text-sm text-gray-500 hover:text-gray-700"
        >
          Выйти
        </button>
      </div>

      {isLoading && <p className="text-gray-500">Загрузка...</p>}
      {error && <p className="text-red-600">{String(error)}</p>}

      {data && (
        <div className="overflow-hidden rounded-lg border bg-white shadow-sm">
          <table className="w-full text-left text-sm">
            <thead className="border-b bg-gray-50">
              <tr>
                <th className="px-4 py-3 font-medium">Название</th>
                <th className="px-4 py-3 font-medium">Фича</th>
                <th className="px-4 py-3 font-medium">Статус</th>
                <th className="px-4 py-3 font-medium">Доля</th>
                <th className="px-4 py-3 font-medium">Исход</th>
                <th className="px-4 py-3 font-medium">Владелец</th>
              </tr>
            </thead>
            <tbody>
              {data.map((exp) => (
                <tr
                  key={exp.id}
                  onClick={() => (window.location.hash = `#/report/${exp.id}`)}
                  className="cursor-pointer border-b hover:bg-gray-50"
                >
                  <td className="px-4 py-3 font-medium">{exp.name}</td>
                  <td className="px-4 py-3 text-gray-600">{exp.feature_name}</td>
                  <td className="px-4 py-3">
                    <span
                      className={`inline-block rounded-full px-2 py-0.5 text-xs font-medium ${STATE_COLORS[exp.state] ?? "bg-gray-100"}`}
                    >
                      {exp.state}
                    </span>
                  </td>
                  <td className="px-4 py-3">{(exp.fraction * 100).toFixed(0)}%</td>
                  <td className="px-4 py-3 text-gray-600">{exp.outcome ?? "—"}</td>
                  <td className="px-4 py-3 text-gray-500">{exp.owner_email ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
