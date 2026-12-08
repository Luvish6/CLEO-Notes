import Head from "next/head"
import Script from "next/script"
import { Bookshelf } from "../components/bookshelf"
import { Skeleton } from "../components/ui/skeleton"

export default function LibraryPage() {
  return (
    <>
      <Head><title>Link Notes · Personal library</title></Head>
      <a className="skip" href="#main">Skip to content</a>
      <div id="app">
        <main className="boot" id="main" aria-busy="true">
          <p role="status">Opening your library…</p>
          <Skeleton className="h-24" />
          <Skeleton className="h-12 w-4/5" />
          <Skeleton className="h-12 w-3/5" />
        </main>
      </div>
      <dialog id="modal" />
      <div id="toast" role="status" />
      <Bookshelf />
      <Script src="/static/app.js" type="module" strategy="afterInteractive" />
    </>
  )
}
