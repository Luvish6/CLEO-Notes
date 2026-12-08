import { Head, Html, Main, NextScript } from "next/document"

export default function Document() {
  return (
    <Html lang="en">
      <Head>
        <meta name="theme-color" content="#f1f3f5" />
        {/* Existing workspace styles are served by the same-origin FastAPI shell. */}
        <link rel="stylesheet" href="/static/style.css" />
        <link rel="stylesheet" href="/static/library.css" />
      </Head>
      <body>
        <Main />
        <NextScript />
      </body>
    </Html>
  )
}
