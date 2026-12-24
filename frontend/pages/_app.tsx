import type { AppProps } from "next/app"
import { useEffect } from "react"
import Script from "next/script"
import "@fontsource-variable/manrope"
import "@fontsource-variable/newsreader"
import "../styles/preview.css"
import "../styles/knowledge.css"
import "../styles/planning.css"
import "../styles/account.css"
import "leaflet/dist/leaflet.css"
import "../styles/travel.css"

export default function App({ Component, pageProps }: AppProps) {
  useEffect(() => {
    if ("serviceWorker" in navigator) void navigator.serviceWorker.register("/capture-worker.js").catch(() => {})
  }, [])
  return <><Component {...pageProps} /><Script src="/static/capture-sync.js" type="module" strategy="afterInteractive" /></>
}
