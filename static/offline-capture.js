import {activeScope, listCaptures, localCatalog, refreshCatalog, recoverCapture, saveCapture, startSync} from "./capture-queue.js"

const byId = id => document.getElementById(id)
const editor = byId("editor")
const workspace = byId("workspace")
const queue = byId("queue")
const submit = editor.querySelector('[type="submit"]')
let scope = ""
let editing = null
let signature = ""
let revision = 0
let catalogKey = ""

document.documentElement.classList.toggle("dark",localStorage.getItem("ln-theme") === "dark")
if ("serviceWorker" in navigator) void navigator.serviceWorker.register("/capture-worker.js").catch(() => {})

function resetEditor() {
  editing = null
  editor.reset()
  byId("editor-heading").textContent = "New capture"
  submit.textContent = "Save capture"
  byId("cancel").hidden = true
  byId("error").textContent = ""
}

function button(label, action) {
  const element = document.createElement("button")
  element.type = "button"
  element.textContent = label
  element.addEventListener("click",action)
  return element
}

function editCapture(row) {
  if (row.owner !== activeScope()) return
  editing = row.id
  byId("editor-heading").textContent = "Recover capture"
  submit.textContent = "Save and retry"
  byId("cancel").hidden = false
  for (const key of ["kind","title","url","content","book"]) editor.elements.namedItem(key).value = row.payload[key] ?? ""
  byId("error").textContent = ""
  editor.elements.namedItem("title").focus()
}

function drawQueue(rows) {
  const next = JSON.stringify(rows.map(row => [row.id,row.status,row.attempts,row.payload]))
  if (next === signature) return
  signature = next
  queue.replaceChildren()
  byId("empty").hidden = rows.length > 0
  byId("retry").disabled = !rows.some(row => row.status === "pending" || row.status === "failed")
  for (const row of rows) {
    const li = document.createElement("li")
    const metadata = document.createElement("div")
    metadata.className = "queue-meta"
    const title = document.createElement("strong")
    title.textContent = row.payload.title || row.payload.url || row.payload.content.slice(0,80)
    const badge = document.createElement("span")
    badge.className = "badge"
    badge.dataset.state = row.status
    badge.textContent = {pending:"Pending",syncing:"Syncing",synced:"Synced",failed:"Failed"}[row.status]
    metadata.append(title,badge)
    li.append(metadata)
    if (row.payload.content || row.payload.url) {
      const details = document.createElement("details")
      const summary = document.createElement("summary")
      summary.textContent = "View capture"
      const body = document.createElement("p")
      body.className = "queue-content"
      body.textContent = [row.payload.url,row.payload.content].filter(Boolean).join("\n\n")
      details.append(summary,body)
      li.append(details)
    }
    if (row.error || row.note) {
      const error = document.createElement("p")
      error.className = row.status === "failed" ? "error" : "quiet"
      error.textContent = row.error || row.note
      li.append(error)
    }
    if (row.status === "failed") li.append(button("Edit and recover",() => editCapture(row)))
    queue.append(li)
  }
}

async function paint() {
  const owner = activeScope()
  const ticket = ++revision
  if (scope !== owner) {
    if (scope && scope !== owner) byId("notice").textContent = ""
    scope = owner;signature = "";catalogKey = ""
    queue.replaceChildren();resetEditor()
  }
  workspace.hidden = !owner
  byId("locked").hidden = !!owner
  byId("connection").textContent = navigator.onLine ? (owner ? "Ready to capture" : "Account locked") : "Offline"
  if (!owner) return
  try {
    const [rows,catalog] = await Promise.all([listCaptures(owner),localCatalog(owner)])
    if (ticket !== revision || activeScope() !== owner) return
    const books = catalog?.books ?? []
    const key = JSON.stringify(books)
    if (catalogKey !== key) {
      catalogKey = key
      const select = editor.elements.namedItem("book")
      const selected = select.value
      select.replaceChildren(new Option("Smart Inbox",""), ...books.map(book => new Option(book.title,book.id)))
      select.value = books.some(book => String(book.id) === selected) ? selected : ""
    }
    drawQueue(rows)
  } catch {
    if (activeScope() === owner) byId("notice").textContent = "Offline storage is unavailable. Keep your text and try again."
  }
}

const sync = startSync(() => void paint())
void paint()
if (navigator.onLine) {
  const known = activeScope()
  void refreshCatalog().catch(error => {
    if (error.status === 401 && known === activeScope()) document.cookie = "cleo_capture_scope=; max-age=0; path=/; SameSite=Strict"
  }).finally(paint)
}
globalThis.cookieStore?.addEventListener("change", () => {if (scope !== activeScope()) void paint()})
addEventListener("pageshow", () => void paint())

editor.addEventListener("submit", async event => {
  event.preventDefault()
  const owner = scope
  const data = Object.fromEntries(new FormData(editor))
  const failed = editing
  submit.disabled = true
  byId("error").textContent = ""
  try {
    if (failed) {
      if (!await recoverCapture(owner,failed,data)) throw new Error("This capture changed. Reopen it to try again.")
    } else await saveCapture(owner,crypto.randomUUID(),data)
    if (scope === owner) {
      resetEditor()
      byId("notice").textContent = "Saved on this device."
    }
    sync.kick()
  } catch (error) {
    if (scope === owner) byId("error").textContent = error.message || "The capture could not be stored. Your text is still here."
  } finally {submit.disabled = false}
})
byId("cancel").addEventListener("click",resetEditor)
byId("retry").addEventListener("click",async () => {
  try {
    const owner = scope
    for (const row of await listCaptures(owner)) {
      if (row.status === "pending" || row.status === "failed") await recoverCapture(owner,row.id)
    }
    sync.kick()
  } catch (error) {byId("notice").textContent = error.message}
})

addEventListener("message",async event => {
  if (event.origin !== location.origin || event.source !== window || event.data?.type !== "cleo-extension-request") return
  const {nonce,action,owner,id,payload} = event.data
  if (typeof nonce !== "string") return
  const respond = data => window.postMessage({type:"cleo-extension-answer",nonce,...data},location.origin)
  try {
    if (action === "scope") {
      respond({ok:true,scope:activeScope()})
    } else if (action === "catalog") {
      let current = activeScope()
      if (navigator.onLine) {
        try {current = (await refreshCatalog()).scope}
        catch (issue) {if (issue.status === 401) throw issue}
      }
      if (!current || current !== activeScope()) throw new Error("Sign in to CLEO Notes before saving.")
      const catalog = await localCatalog(current)
      if (current !== activeScope()) throw new Error("The CLEO Notes account changed. Reopen the popup.")
      respond({ok:true,scope:current,books:catalog?.books ?? []})
    } else if (action === "save") {
      const row = await saveCapture(owner,id,payload)
      sync.kick()
      respond({ok:true,status:row.status})
    }
  } catch (error) {respond({ok:false,error:error.message || "Unable to access the capture queue."})}
})
