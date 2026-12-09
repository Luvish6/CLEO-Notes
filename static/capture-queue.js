const STORE = "captures"
const LEASE = 25_000
const PULSE = 4_000
let dbPromise

function database() {
  if (!dbPromise) dbPromise = new Promise((resolve, reject) => {
    const request = indexedDB.open("cleo-offline-capture", 1)
    request.onupgradeneeded = () => {
      const db = request.result
      db.createObjectStore(STORE, {keyPath:"id"}).createIndex("owner", "owner")
      db.createObjectStore("catalog", {keyPath:"scope"})
    }
    request.onerror = () => reject(request.error)
    request.onsuccess = () => {
      request.result.onversionchange = () => {request.result.close();dbPromise = undefined}
      resolve(request.result)
    }
  }).catch(error => {dbPromise = undefined;throw error})
  return dbPromise
}

async function transact(name, mode, build) {
  const db = await database()
  return new Promise((resolve, reject) => {
    const tx = db.transaction(name, mode)
    let result
    tx.onerror = tx.onabort = () => reject(tx.error ?? new Error("Offline storage was interrupted."))
    tx.oncomplete = () => resolve(result)
    try {build(tx.objectStore(name), value => {result = value})}
    catch (error) {tx.abort();reject(error)}
  })
}

function read(name, query) {
  return transact(name, "readonly", (store, result) => {
    const request = query(store)
    request.onsuccess = () => result(request.result)
  })
}

function write(name, data) {
  return transact(name, "readwrite", store => store.put(data))
}

function modify(id, update) {
  return transact(STORE, "readwrite", (store, done) => {
    const request = store.get(id)
    request.onsuccess = () => {
      const next = request.result && update(request.result)
      if (next) store.put(next)
      done(next || null)
    }
  })
}

export function activeScope() {
  return document.cookie.match(/(?:^|;\s*)cleo_capture_scope=([a-f0-9]{32})(?:;|$)/)?.[1] || ""
}

function requireScope(owner) {
  if (!owner || owner !== activeScope()) throw new Error("Open CLEO Notes and sign in to the account that owns this capture.")
}

export function capturePayload(input) {
  const kind = input.kind === "link" ? "link" : "note"
  const url = String(input.url || "").trim()
  const title = String(input.title || "").trim()
  const content = String(input.content || "").trim()
  if (url.length > 2048 || title.length > 200 || content.length > 30000) throw new Error("The capture exceeds the URL, title, or text limit.")
  if (url) {
    const parsed = new URL(url)
    if (!["https:", "http:"].includes(parsed.protocol) || parsed.username || parsed.password) throw new Error("Enter a public HTTPS or HTTP URL.")
  }
  if (kind === "link" && !url) throw new Error("Enter a URL for this capture.")
  if (kind === "note" && !content) throw new Error("Enter some text for this note.")
  const book = input.book ? Number(input.book) : null
  if (book !== null && (!Number.isSafeInteger(book) || book < 1)) throw new Error("Choose a valid book.")
  const provenance = input.provenance === "transcript" ? "transcript" : "caption"
  return {kind,url,title,content,book,provenance}
}

export function listCaptures(owner) {
  if (!owner || owner !== activeScope()) return Promise.resolve([])
  return read(STORE, store => store.index("owner").getAll(owner)).then(rows =>
    owner === activeScope() ? rows.sort((a,b) => b.created - a.created) : [])
}

export function localCatalog(owner) {
  if (!owner || owner !== activeScope()) return Promise.resolve(null)
  return read("catalog", store => store.get(owner))
}

export async function refreshCatalog() {
  const response = await fetch("/api/capture-context", {cache:"no-store",signal:AbortSignal.timeout(8_000)})
  if (!response.ok) {
    const error = new Error(response.status === 401 ? "Sign in to CLEO Notes to unlock your captures." : "The library is unavailable.")
    error.status = response.status
    throw error
  }
  const result = await response.json()
  requireScope(result.scope)
  await write("catalog",result)
  return result
}

export function saveCapture(owner, id, input) {
  requireScope(owner)
  if (!/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i.test(id)) throw new Error("Invalid capture ID.")
  const payload = capturePayload(input)
  return transact(STORE, "readwrite", (store, done) => {
    const request = store.get(id)
    request.onsuccess = () => {
      const existing = request.result
      if (existing) {
        const same = existing.owner === owner && JSON.stringify(existing.payload) === JSON.stringify(payload)
        done(same ? existing : null)
        return
      }
      const row = {id,owner,payload,created:Date.now(),status:"pending",attempts:0,nextAt:0}
      store.add(row)
      done(row)
    }
  }).then(row => {
    if (!row) throw new Error("This capture ID is already in use. Start a new capture.")
    return row
  })
}

export function recoverCapture(owner, id, input) {
  requireScope(owner)
  const payload = input ? capturePayload(input) : null
  return modify(id, row => row.owner === owner && ["failed","pending"].includes(row.status) &&
    (!input || row.status === "failed") ? {
      ...row,payload:payload || row.payload,status:"pending",attempts:0,nextAt:0,error:"",
    } : null)
}

async function deliver(row) {
  try {
    requireScope(row.owner)
    const response = await fetch("/api/items", {
      method:"POST",headers:{"Content-Type":"application/json"},signal:AbortSignal.timeout(12_000),
      body:JSON.stringify({...row.payload,capture_id:row.id,capture_scope:row.owner}),
    })
    const data = await response.json().catch(() => ({}))
    if (response.ok && ("id" in data)) return {
      status:"synced",item:data.id,error:"",
      note:data.id === null ? "This capture already synced and the library item was later deleted." :
        data.duplicate ? "This URL was already saved in your library." : "",
    }
    if (response.ok || response.status === 401 || response.status === 429 || response.status >= 500) {
      return {status:"pending",error:response.status === 401 ? "Sign in to resume." : "The library could not confirm the save. Retrying automatically."}
    }
    return {status:"failed",error:typeof data.detail === "string" ? data.detail : "Check your capture and retry."}
  } catch {
    return {status:"pending",error:"Waiting for a connection to CLEO Notes."}
  }
}

export function startSync(onChange) {
  let working = false
  let stopped = false
  const channel = new BroadcastChannel("cleo-capture-changes")
  const notice = () => {onChange();channel.postMessage("changed")}
  channel.onmessage = () => onChange()
  async function tick() {
    const owner = activeScope()
    if (working || stopped || !owner || !navigator.onLine) return
    working = true
    try {
      const rows = await listCaptures(owner)
      const now = Date.now()
      if (!rows.some(row => row.status === "pending" && row.nextAt <= now || row.status === "syncing" && row.leasedUntil <= now)) return
      const catalog = await refreshCatalog()
      if (catalog.scope !== owner) return
      for (const item of rows.reverse()) {
        if (stopped || owner !== activeScope()) break
        const now = Date.now()
        const lease = crypto.randomUUID()
        const claimed = await modify(item.id, row => {
          const due = row.status === "pending" && row.nextAt <= now || row.status === "syncing" && row.leasedUntil <= now
          return row.owner === owner && due ? {...row,status:"syncing",lease,leasedUntil:now+LEASE} : null
        })
        if (!claimed) continue
        notice()
        const result = await deliver(claimed)
        await modify(item.id, row => row.lease === lease ? {
          ...row,...result,lease:"",leasedUntil:0,attempts:row.attempts+1,
          nextAt:Date.now()+Math.min(120_000, 4000*2**Math.min(row.attempts,5)),
        } : null)
        notice()
        if (result.status === "pending") break
      }
    } catch (error) {
      if (error.status === 401 && owner === activeScope()) {
        document.cookie = "cleo_capture_scope=; max-age=0; path=/; SameSite=Strict"
        notice()
      }
    } finally {working = false}
  }
  function wake() {onChange();void tick()}
  const interval = setInterval(wake,PULSE)
  addEventListener("online",wake)
  addEventListener("focus",wake)
  void tick()
  return {
    kick() {notice();void tick()},
    stop() {stopped = true;clearInterval(interval);removeEventListener("online",wake);removeEventListener("focus",wake);channel.close()},
  }
}
