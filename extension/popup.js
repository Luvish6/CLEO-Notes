const origin = "http://127.0.0.1:8000"
const capturePage = origin + "/capture/"
const form = document.getElementById("capture")
const save = document.getElementById("save")
const status = document.getElementById("status")
const connector = document.getElementById("connect")
let target
let scope = ""
let boundScope = ""
let captureId = crypto.randomUUID()

function tell(message) {status.textContent = message}
function field(key) {return form.elements.namedItem(key)}
function lockDraft() {
  scope = ""
  save.disabled = true
  form.dataset.locked = "true"
  field("book").replaceChildren(new Option("Smart Inbox",""))
  tell("The library account changed. Reconnect to the original account to resume this draft.")
}
function httpUrl(value) {
  try {
    const url = new URL(value)
    return ["https:", "http:"].includes(url.protocol) && !url.username && !url.password ? url.href : ""
  } catch {return ""}
}

function setCurrentPage() {
  const url = httpUrl(target?.url)
  if (!url) {tell("This tab cannot be captured. Enter a URL or a note.");return}
  field("kind").value = "link"
  field("url").value = url
  field("title").value = String(target.title || "").slice(0,200)
}

// This function executes only after an explicit click in the action popup.
// It excludes editable controls, password fields, and cross-frame inspection.
function readSelection() {
  const selection = window.getSelection()
  const privateControl = "input,textarea,select,[contenteditable]:not([contenteditable=false])"
  if (!selection || !selection.rangeCount || selection.isCollapsed || document.activeElement?.closest(privateControl)) return ""
  const range = selection.getRangeAt(0)
  const ancestor = range.commonAncestorContainer
  const element = ancestor.nodeType === Node.ELEMENT_NODE ? ancestor : ancestor.parentElement
  if (element?.closest(privateControl) ||
      Array.from(element?.querySelectorAll(privateControl) || []).some(control => range.intersectsNode(control))) return ""
  return selection.toString().trim().slice(0,30_001)
}

async function findLibrary() {
  const tabs = await chrome.tabs.query({url:origin+"/capture/*"})
  return tabs.find(tab => tab.url === capturePage)?.id
}

async function send(action, payload = {}, open = false) {
  let tabId = await findLibrary()
  if (tabId === undefined && open) tabId = (await chrome.tabs.create({url:capturePage,active:false})).id
  if (tabId === undefined) throw new Error("Connect to your local CLEO Notes library.")
  for (let attempt = 0; attempt < (open ? 16 : 1); attempt++) {
    try {
      const response = await chrome.tabs.sendMessage(tabId,{action,...payload})
      if (!response?.ok) return Promise.reject(new Error(response?.error || "CLEO Notes could not save this capture."))
      return response
    } catch (error) {
      if (!open || attempt === 15) throw new Error("Open your local CLEO Notes capture tab and sign in, then retry.")
      await new Promise(resolve => setTimeout(resolve,250))
    }
  }
}

async function connect(open = false) {
  connector.disabled = true
  save.disabled = true
  try {
    const response = await send("catalog",{},open)
    if (boundScope && response.scope !== boundScope) {lockDraft();return}
    scope = response.scope
    boundScope = scope
    delete form.dataset.locked
    const book = field("book")
    const existing = book.value
    book.replaceChildren(new Option("Smart Inbox",""),...response.books.map(entry => new Option(entry.title,entry.id)))
    book.value = response.books.some(entry => String(entry.id) === existing) ? existing : ""
    tell("Ready to save to your capture queue.")
  } catch (error) {
    scope = ""
    tell(error.message)
  } finally {connector.disabled = false;save.disabled = !scope}
}

document.getElementById("page").addEventListener("click",setCurrentPage)
document.getElementById("selection").addEventListener("click",async () => {
  if (!target?.id || !httpUrl(target.url)) {tell("Select text in a regular webpage first.");return}
  try {
    const [entry] = await chrome.scripting.executeScript({target:{tabId:target.id},func:readSelection})
    if (!entry?.result) {tell("Select visible webpage text outside editable fields, then try again.");return}
    if (entry.result.length > 30_000) {tell("Choose a shorter selection. The limit is 30,000 characters.");return}
    if (field("content").value.trim() && field("content").value.trim() !== entry.result) {
      tell("Clear the Notes field before replacing it with a selection.");return
    }
    setCurrentPage()
    field("kind").value = "note"
    field("content").value = entry.result
    tell("Selected text added. Review it before saving.")
  } catch {tell("This browser page does not allow access to its selection.")}
})
connector.addEventListener("click",() => void connect(true))
form.addEventListener("submit",async event => {
  event.preventDefault()
  if (!scope || save.disabled) return
  save.disabled = true
  try {
    const result = await send("save",{owner:scope,id:captureId,payload:Object.fromEntries(new FormData(form))})
    tell(result.status === "synced" ? "Already synced to CLEO Notes." : "Saved to the local capture queue.")
    form.reset()
    captureId = crypto.randomUUID()
  } catch (error) {tell(error.message)}
  finally {save.disabled = !scope}
})
chrome.tabs.query({active:true,currentWindow:true}).then(([tab]) => {
  target = tab
  if (target?.url && target.url !== capturePage) setCurrentPage()
})
setInterval(() => {
  const owner = scope
  if (!owner) return
  void send("scope").then(response => {
    if (scope === owner && response.scope !== owner) lockDraft()
  }, () => {})
},1000)
void connect()
