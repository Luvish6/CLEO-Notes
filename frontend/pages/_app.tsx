import type { AppProps } from "next/app"
import "../styles/preview.css"
import "leaflet/dist/leaflet.css"
import "../styles/travel.css"

export default function App({ Component, pageProps }: AppProps) {
  return <Component {...pageProps} />
}
