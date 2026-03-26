import { useState, useEffect } from "react"
import Login from "./pages/Login"
import Experiments from "./pages/Experiments"
import Report from "./pages/Report"

function useHash() {
  const [hash, setHash] = useState(window.location.hash)
  useEffect(() => {
    const handler = () => setHash(window.location.hash)
    window.addEventListener("hashchange", handler)
    return () => window.removeEventListener("hashchange", handler)
  }, [])
  return hash
}

export default function App() {
  const hash = useHash()
  const token = localStorage.getItem("token")

  if (!token) return <Login />

  const reportMatch = hash.match(/^#\/report\/(.+)$/)
  if (reportMatch) return <Report id={reportMatch[1]} />

  return <Experiments />
}
