import { useRef, useState } from "react"
import type { FormEvent } from "react"
import { api, download, fields } from "./client"
import { Brand, Form, Heading } from "./primitives"
import type { Library } from "./types"

export interface Capabilities {
  pdf?: boolean
  ocr?: boolean
  answer_mode?: "extractive" | "ollama" | "hosted"
  email_auth?: boolean
}

type AuthMode = "login" | "register" | "demo"

export function AuthScreen({loadIssue, enter, emailAuth}: {loadIssue: string; enter: (registered: boolean) => Promise<void>; emailAuth?: boolean}) {
  const [signup,setSignup] = useState(false)
  const [visible,setVisible] = useState(false)
  const [busy,setBusy] = useState<AuthMode | null>(null)
  const [error,setError] = useState("")
  const [notice,setNotice] = useState("")
  const [invalid,setInvalid] = useState<{name: string; reason: string} | null>(null)
  const heading = useRef<HTMLHeadingElement>(null)

  async function authenticate(mode: AuthMode, data?: FormData) {
    if (busy) return
    setBusy(mode);setError("");setNotice("")
    try {
      const result = await api<{verification_required?:boolean}>(mode,"POST",data ? {
        email:fields(data,"email"),password:fields(data,"password"),name:fields(data,"name"),
      } : undefined)
      if (result?.verification_required) {
        setSignup(false);setVisible(false)
        setNotice("Check your email to confirm your account, then sign in.")
        return
      }
      await enter(mode === "register")
    } catch (issue) {
      setError(issue instanceof Error ? issue.message : "Unable to open your library. Try again.")
    } finally {setBusy(null)}
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const email = form.elements.namedItem("email") as HTMLInputElement
    const password = form.elements.namedItem("password") as HTMLInputElement
    const emailInvalid = !email.validity.valid || (signup && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.value.trim()))
    const passwordInvalid = password.value.length < 10 || password.value.length > 128
    if (emailInvalid || passwordInvalid) {
      setError("")
      setInvalid(emailInvalid ? {name:"email",reason:"Enter a valid email address."} :
        {name:"password",reason:"Enter a password with 10 to 128 characters."})
      const field = emailInvalid ? email : password
      field.focus()
      return
    }
    setInvalid(null)
    void authenticate(signup ? "register" : "login", new FormData(form))
  }

  function switchMode() {
    setSignup(!signup);setVisible(false);setInvalid(null);setError("");setNotice("")
    requestAnimationFrame(() => heading.current?.focus())
  }

  return <main className="account-shell" id="main">
    <div className="account-folio">
      <Brand/>
      <div className="folio-imprint" aria-hidden="true"><span>C</span></div>
      <div><p className="folio-title">Keep the good things you find.</p>
        <p className="folio-description">A private library for the links, notes and ideas you want to return to.</p></div>
    </div>
    <section className="account-entry" aria-labelledby="account-heading">
      <div><h1 id="account-heading" tabIndex={-1} ref={heading}>{signup ? "Create your account" : "Sign in to your library"}</h1>
        <p className="muted">{signup ? "Start with an empty library and make it yours." : "Pick up where you left off."}</p></div>
      <form key={String(signup)} className="form account-form" onSubmit={submit} noValidate aria-busy={busy !== null}>
        {signup && <label>Name<input name="name" autoComplete="name" maxLength={70} disabled={busy !== null}/></label>}
        <label>Email<input name="email" type="email" autoComplete="email" maxLength={254} required disabled={busy !== null}
          aria-invalid={invalid?.name === "email" || undefined} aria-describedby={invalid?.name === "email" ? "auth-validation" : undefined}
          onChange={() => {if (invalid?.name === "email") setInvalid(null)}}/></label>
        <div className="auth-password">
          <label htmlFor="account-password">Password</label>
          <div><input id="account-password" name="password" type={visible ? "text" : "password"}
            autoComplete={signup ? "new-password" : "current-password"} required maxLength={128} disabled={busy !== null}
            aria-invalid={invalid?.name === "password" || undefined}
            aria-describedby={invalid?.name === "password" ? "auth-validation" : signup ? "auth-password-help" : undefined}
            onChange={() => {if (invalid?.name === "password") setInvalid(null)}}/>
          <button type="button" disabled={busy !== null} onClick={() => setVisible(!visible)}>{visible ? "Hide password" : "Show password"}</button></div>
          {signup && <small id="auth-password-help">Use at least 10 characters.</small>}
        </div>
        {invalid && <p id="auth-validation" className="form-error" role="alert">{invalid.reason}</p>}
        {(error || loadIssue) && <p className="form-error" role="alert">{error || loadIssue}</p>}
        {notice && <p role="status">{notice}</p>}
        <button className="primary" disabled={busy !== null}>
          {busy === "login" ? "Signing in…" : busy === "register" ? "Creating account…" : signup ? "Create account" : "Sign in"}
        </button>
      </form>
      <div className="account-options">
        <button disabled={busy !== null} onClick={switchMode}>{signup ? "Sign in" : "Create account"}</button>
        {emailAuth ? <a className="btn" href="/static/account-access.html">Reset password</a> :
          <button disabled={busy !== null} onClick={() => void authenticate("demo")}>{busy === "demo" ? "Opening demo…" : "Explore demo library"}</button>}
      </div>
    </section>
  </main>
}

const guide = [
  ["▤","Books","Gather related sources and notes in a book."],
  ["↓","Smart Inbox","Save a source now and file it when you’re ready."],
  ["✦","Ask Your Book","Search your sources and follow citations back to the original."],
  ["⌘","Study practice","Review flashcards and take quizzes built from your saved text."],
  ["✈","Travel Books","Keep places, notes, a map and your itinerary together."],
]

export function LibraryGuide({hasBooks, start, close}: {hasBooks: boolean; start: () => void; close: () => void}) {
  return <div className="library-guide">
    <p className="muted">A short tour of your workspace. You can revisit it from Settings.</p>
    <ul>{guide.map(([icon,title,description]) => <li key={title}>
      <span aria-hidden="true">{icon}</span><div><h3>{title}</h3><p>{description}</p></div>
    </li>)}</ul>
    <div className="actions"><button className="primary" onClick={start}>{hasBooks ? "Save a source" : "Create your first book"}</button>
      <button onClick={close}>Skip for now</button></div>
  </div>
}

export function Settings({library, capabilities, dark, theme, saveSchedule, signOut, deleteAccount, guide}: {
  library: Library; capabilities: Capabilities | null; dark: boolean; theme: () => void;
  saveSchedule: (days: number[]) => Promise<void>; signOut: () => Promise<void>; deleteAccount: () => void; guide: () => void
}) {
  const mode = capabilities?.answer_mode
  const [busy,setBusy] = useState(false)
  return <div className="settings-workspace">
    <Heading main text="Settings"/>
    <div className="settings-grid">
      <section className="panel settings-panel" aria-labelledby="appearance-heading">
        <h2 id="appearance-heading">Appearance</h2>
        <p className="muted">Your theme applies to this browser.</p>
        <div className="actions"><button aria-pressed={dark} onClick={theme}>Switch theme</button><small>{dark ? "Dark" : "Light"} is active</small></div>
      </section>
      <section className="panel settings-panel" aria-labelledby="intelligence-heading">
        <h2 id="intelligence-heading">AI and integrations</h2>
        <dl className="settings-status">
          <div><dt>Extractive answers</dt><dd>Available</dd></div>
          <div><dt>Optional model answers</dt><dd>{mode === "ollama" ? "Local Ollama configured" :
            mode === "hosted" ? "Hosted model configured" : mode === "extractive" ? "Not configured" : "Status unavailable"}</dd></div>
          <div><dt>PDF text extraction</dt><dd>{capabilities?.pdf === undefined ? "Status unavailable" : capabilities.pdf ? "Available" : "Not installed"}</dd></div>
          <div><dt>Screenshot text extraction</dt><dd>{capabilities?.ocr === undefined ? "Status unavailable" : capabilities.ocr ? "Available" : "Not installed"}</dd></div>
        </dl>
        <p className="muted">Optional models are configured on the server. CLEO uses saved excerpts when a model is unavailable.</p>
      </section>
      <section className="panel settings-panel" aria-labelledby="review-heading">
        <h2 id="review-heading">Review schedule</h2>
        <p className="muted">Set three increasing day offsets from the date you save an item.</p>
        <Form text="Save schedule" submit={data => saveSchedule([1,2,3].map(step => Number(data.get("review-"+step))))}>
          <div className="settings-offsets">{(library.review_days ?? [1,3,7]).map((day,index) =>
            <label key={index}>Review {index+1} (days)<input type="number" min={1} max={365} required
              name={`review-${index+1}`} defaultValue={day}/></label>)}</div>
        </Form>
      </section>
      <section className="panel settings-panel" aria-labelledby="account-settings-heading">
        <h2 id="account-settings-heading">Account and data</h2>
        <p className="settings-email">{library.user.email}</p>
        <p className="muted">Export your library’s saved text and metadata as JSON.</p>
        <div className="actions">
          <button onClick={() => download("cleo-notes.json",JSON.stringify(library,null,2),"application/json")}>Export library JSON</button>
          <button disabled={busy} onClick={async () => {
            setBusy(true)
            try {await signOut()}
            finally {setBusy(false)}
          }}>{busy ? "Signing out…" : "Sign out"}</button>
        </div>
        <div className="settings-account-footer actions"><button onClick={guide}>Open library tour</button>
          <button className="danger" onClick={deleteAccount}>Delete account</button></div>
      </section>
    </div>
  </div>
}
