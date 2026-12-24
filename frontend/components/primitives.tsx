import { useEffect, useId, useRef, useState } from "react"
import type { FormEvent, ReactNode } from "react"

export function Heading({text, action, main = false}: {text: string; action?: ReactNode; main?: boolean}) {
  return <div className="head">{main ? <h1>{text}</h1> : <h2>{text}</h2>}{action}</div>
}

export function Brand() {
  return <div className="brand"><span className="cleo-mark" aria-hidden="true">C</span><span>CLEO Notes</span></div>
}

export function Empty({children}: {children: ReactNode}) { return <div className="empty">{children}</div> }

export function Dialog({title, close, children, className}: {title: string; close: () => void; children: ReactNode; className?: string}) {
  const ref = useRef<HTMLDialogElement>(null)
  const titleId = useId()
  useEffect(() => {
    const element = ref.current
    element?.showModal()
    return () => element?.close()
  }, [])
  return <dialog ref={ref} className={className} aria-labelledby={titleId} onCancel={event => { event.preventDefault(); close() }}>
    <div className="head"><h2 id={titleId}>{title}</h2><button onClick={close}>Close</button></div>
    {children}
  </dialog>
}

export function Form({submit, text, children, after, reset}: {
  submit: (fields: FormData) => Promise<void>; text: string; children: ReactNode; after?: ReactNode; reset?: boolean
}) {
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState("")
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    const form = event.currentTarget
    const data = new FormData(form)
    setBusy(true); setError("")
    try { await submit(data); if (reset) form.reset() } catch (issue) {
      setError(issue instanceof Error ? issue.message : "The change could not be saved.")
    } finally { setBusy(false) }
  }
  return <form className="form" onSubmit={save} aria-busy={busy}>
    {children}
    {error && <p className="form-error" role="alert">{error}</p>}
    <div className="actions end">{after}<button className="primary" disabled={busy}>{busy ? "Working…" : text}</button></div>
  </form>
}
