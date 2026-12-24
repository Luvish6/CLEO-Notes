import Head from "next/head"
import { Workspace } from "../components/workspace"

export default function LibraryPage() {
  return <>
    <Head><title>CLEO Notes · Personal library</title></Head>
    <a className="skip" href="#main">Skip to content</a>
    <Workspace/>
  </>
}
