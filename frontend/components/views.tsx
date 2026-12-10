import { useEffect, useRef, useState } from "react"
import { api, download, fields } from "./client"
import { Bookshelf } from "./bookshelf"
import { Empty, Form, Heading } from "./primitives"
import type { Answer, Book, Destination, Item, Library, Popup, Reference, Task } from "./types"
import { provenance } from "./types"

type Open = (popup: Popup) => void
export type ReviewAction = "done" | "snooze" | "dismiss"
type Review = (id: number, action: ReviewAction) => void
type Toggle = (task: Task, done: boolean) => void

export function ItemList({items, open, review, grid = false, suggestions, empty = "No saved items match these filters."}: {
  items: Item[]; open: Open; review?: Review; grid?: boolean; suggestions?: Record<number,Reference>; empty?: string
}) {
  if (!items.length) return <Empty>{empty}</Empty>
  return <div className={grid ? "grid" : "list"}>
    {items.map(item => <article className="row" key={item.id}>
      {item.thumbnail_mime || item.mime?.startsWith("image/") ? <img className="item-thumb" alt="" loading="lazy" src={`/api/items/${item.id}/${item.thumbnail_mime ? "thumbnail" : "attachment"}`}/> :
        <span className={`symbol ${item.platform}`} aria-hidden="true">{({YouTube:"▶",Instagram:"◎",LinkedIn:"in",Web:"↗",Note:"≡",Photo:"▨",PDF:"▧"} as Record<string,string>)[item.platform] || "↗"}</span>}
      <div className="row-data"><button onClick={() => open({type:"item",id:item.id})}>{item.title}</button>
        <small>{item.platform} · {provenance[item.provenance] ?? item.provenance}{item.favorite ? " · ★" : ""}</small>
        {item.job !== "ready" && <small className="processing">{item.job === "queued" ? "Metadata queued" : "Metadata unavailable"}</small>}
        {item.summary && <small>{item.summary}</small>}
        {suggestions?.[item.id] && <small>Suggested book: {suggestions[item.id].title}</small>}
      </div>
      {review ? <div className="actions"><button onClick={() => review(item.id,"snooze")}>Snooze</button><button onClick={() => review(item.id,"dismiss")}>Dismiss</button><button onClick={() => review(item.id,"done")}>Done</button></div> :
        <span className="pill">{item.state}</span>}
    </article>)}
  </div>
}

export function Tasks({rows, open, toggle}: {rows: Task[]; open: Open; toggle: Toggle}) {
  if (!rows.length) return <Empty>No tasks yet.</Empty>
  return <div className="list">{rows.map(task => <div key={task.id} className="row">
    <input type="checkbox" checked={!!task.done} onChange={event => toggle(task,event.target.checked)} aria-label={"Complete "+task.title}/>
    <div className="row-data"><button onClick={() => open({type:"task",id:task.id})}>{task.title}</button>
      <small>{task.due || "No due date"}</small></div>
    {task.priority && task.priority !== "normal" && <span className="pill">{task.priority} priority</span>}
  </div>)}</div>
}

export function reviewItems(items: Item[]) {
  return items.filter(item => item.state !== "done" && (item.state === "unread" || item.favorite) &&
    item.review_step < 3 && item.review_at <= Date.now()/1000)
}

export function Dashboard({library, go, open, save, toggle}: {
  library: Library; go: (target: Destination) => void; open: Open; save: (url: string) => Promise<void>; toggle: Toggle
}) {
  const {books, items, tasks, user} = library
  const active = books.filter(book => !book.archived)
  const activeById = new Map(active.map(book => [book.id, book]))
  const reading = items.flatMap(item => {
    const book = item.book === null ? undefined : activeById.get(item.book)
    return item.state === "read" && book ? [{item, book}] : []
  }).slice(0,3)
  const stats = [["Saved items",items.length],["Books",active.length],["Unread",items.filter(item => item.state === "unread").length],
    ["Completed",items.filter(item => item.state === "done").length]]
  const upcoming = tasks.filter(task => !task.done && task.due).sort((a,b) => a.due.localeCompare(b.due)).slice(0,3)
  const now = new Date()
  const date = [now.getFullYear(),now.getMonth()+1,now.getDate()].map(value => String(value).padStart(2,"0")).join("-")
  const focus = tasks.filter(task => !task.done && (task.priority === "high" || !!task.due && task.due <= date))
    .sort((a,b) => (a.due || "9999").localeCompare(b.due || "9999")).slice(0,3)
  return <div className="library-dashboard">
    <div className="desk-intro">
      <div className="desk-heading">
        <time dateTime={date}>{now.toLocaleDateString(undefined,{weekday:"long",month:"long",day:"numeric"})}</time>
        <h1>Welcome, {user.name.split(" ")[0]}.</h1>
      </div>
      <section className="cleo-capture">
        <div className="capture-heading"><h2>Quick Save</h2><p>To Smart Inbox</p></div>
        <Form text="Save link" reset submit={async data => { await save(fields(data,"url")); }}>
          <input name="url" aria-label="URL to save" type="url" maxLength={2048} required placeholder="Paste a URL" />
        </Form>
      </section>
    </div>
    <dl className="desk-stats">{stats.map(([label,total]) => <div key={label}><dt>{label}</dt><dd>{total}</dd></div>)}</dl>
    <section className="desk-shelf"><Heading text="Your books" action={<div className="actions">
      {active.length > 4 && <button onClick={() => go({page:"books"})}>View all books</button>}
      <button className="primary" onClick={() => open({type:"book"})}>+ New book</button>
    </div>}/>
      {active.length ? <Bookshelf books={active.slice(0,4)} items={items}
        open={id => go({page:active.find(book => book.id === id)?.travel_destination ? "travel" : "book",id})}/> :
        <Empty>Create a book for the sources you want to keep together.</Empty>}</section>
    <div className="desk-activity"><div className="stack">
      {reading.length > 0 && <section className="desk-reading">
        <Heading text="Continue reading"/>
        <ul>{reading.map(({item, book}) => <li key={item.id}><button onClick={() => open({type:"item",id:item.id})}>
          <span className={`nav-book-mark ${book.color}`} aria-hidden="true"/>
          <span className="reading-label"><strong>{item.title}</strong><small>{book.title}</small></span>
        </button></li>)}</ul>
      </section>}
      <section><Heading text="Recent saves" action={<button onClick={() => go({page:"items"})}>View all</button>}/>
        <ItemList items={items.slice(0,5)} open={open} empty="Saved links, notes and photos will appear here."/></section>
    </div><div className="stack">
      <section><Heading text="Daily Focus"/>
        {focus.length ? <Tasks rows={focus} open={open} toggle={toggle}/> : <Empty>No overdue, due today, or high-priority tasks.</Empty>}</section>
      <section><Heading text="Today’s review" action={<button onClick={() => go({page:"review"})}>Open</button>}/>
        <ItemList items={reviewItems(items).slice(0,3)} open={open} empty="You’re caught up for today."/></section>
      <section><Heading text="Upcoming tasks" action={<button onClick={() => go({page:"tasks"})}>View tasks</button>}/>
        <Tasks rows={upcoming} open={open} toggle={toggle}/></section>
    </div></div>
  </div>
}

export function Browse({items, book, title, inbox, go, open, focusSearch}: {
  items: Item[]; book?: Book; title: string; inbox: boolean; go: (target: Destination) => void; open: Open; focusSearch: boolean
}) {
  const [query,setQuery] = useState("")
  const [platform,setPlatform] = useState("")
  const [status,setStatus] = useState("")
  const [sort,setSort] = useState("")
  const [date,setDate] = useState("")
  const [tag,setTag] = useState("")
  const [favorite,setFavorite] = useState(false)
  const [grid,setGrid] = useState(false)
  const [meaning,setMeaning] = useState<{query: string; ids: number[]} | null>(null)
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState("")
  const [suggestions,setSuggestions] = useState<Record<number,Reference>>({})
  const search = useRef<HTMLInputElement>(null)
  useEffect(() => { if (focusSearch) search.current?.focus() }, [focusSearch])
  useEffect(() => {
    if (!inbox) return
    let live = true
    api<{suggestions: Record<number,Reference>}>("inbox/suggestions").then(
      result => {if (live) setSuggestions(result.suggestions)}, () => {},
    )
    return () => {live = false}
  }, [inbox,items])
  const words = query.toLowerCase().trim().split(/\s+/).filter(Boolean)
  const semantic = meaning?.query === query ? meaning.ids : undefined
  const matching = items.map(item => {
    const sources = [item.title,item.content,item.ocr_text ?? "",item.summary,item.tags,item.url ?? ""].map(value => value.toLowerCase())
    return {item, matches: words.every(word => sources.some(value => value.includes(word))),
      relevance: words.reduce((sum,word) => sum + Number(sources[0].includes(word)),0)}
  }).filter(({item,matches}) => (semantic ? semantic.includes(item.id) : matches) &&
    (!platform || item.platform === platform) && (!status || item.state === status) &&
    (!favorite || item.favorite) && (!tag || item.tags.toLowerCase().includes(tag.toLowerCase())) &&
    (!date || item.created * 1000 >= new Date(date + "T00:00:00").getTime()))
  matching.sort((a,b) => semantic ? semantic.indexOf(a.item.id) - semantic.indexOf(b.item.id) :
    sort === "old" ? a.item.created - b.item.created || a.item.id - b.item.id :
    sort === "relevance" ? b.relevance - a.relevance : sort === "favorite" ? Number(b.item.favorite)-Number(a.item.favorite) : 0)
  async function meaningSearch() {
    if (!query.trim()) { search.current?.focus(); return }
    setBusy(true); setError("")
    try {
      const result = await api<{ids:number[]}>("search","POST",{question:query,book:book?.id ?? null,inbox_only:inbox})
      setMeaning({query,ids:result.ids})
    } catch (issue) { setError(issue instanceof Error ? issue.message : "Search failed.") }
    finally { setBusy(false) }
  }
  function markdown() {
    if (!book) return
    download("cleo-notes-book.md", [`# ${book.title}`,book.description,
      ...items.map(item => [`## ${item.title}`,item.url,item.summary,item.content].filter(Boolean).join("\n\n"))].join("\n\n"),"text/markdown")
  }
  return <><Heading text={title} main action={book ?
    <button onClick={() => open({type:"book",id:book.id})}>Edit book</button> :
    <button className="primary" onClick={() => open({type:"capture",kind:"link"})}>+ Add item</button>}/>
    <p className="muted">{book?.description || (inbox ? "Saves waiting to find a book." : "Browse your saved sources.")}</p>
    {book && <div className="toolbar">
      {book.travel_destination && <button onClick={() => go({page:"travel",id:book.id})}>Travel planner</button>}
      <button className="primary" onClick={() => open({type:"capture",kind:"link"})}>+ Add item</button>
      <button onClick={() => open({type:"brief",id:book.id})}>Book Brief</button>
      <button onClick={() => open({type:"study",id:book.id})}>Study practice</button>
      <button onClick={() => go({page:"ask",id:book.id})}>Ask this book</button>
      <button onClick={markdown}>Export Markdown</button><button onClick={() => window.print()}>Print / PDF</button>
    </div>}
    <div className="toolbar">
      <input ref={search} type="search" aria-label="Search saved items" value={query} placeholder="Search saved items…" onChange={event => {setQuery(event.target.value);setMeaning(null)}}/>
      <select aria-label="Platform" value={platform} onChange={event => setPlatform(event.target.value)}><option value="">All platforms</option>
        {[...new Set(items.map(item => item.platform))].sort().map(value => <option key={value}>{value}</option>)}</select>
      <select aria-label="Reading status" value={status} onChange={event => setStatus(event.target.value)}><option value="">Any status</option>
        {["unread","read","done"].map(value => <option key={value}>{value}</option>)}</select>
      <select aria-label="Sort" value={sort} onChange={event => setSort(event.target.value)}><option value="">Newest</option>
        <option value="old">Oldest</option><option value="relevance">Relevance</option><option value="favorite">Favorites first</option></select>
      <input type="date" aria-label="Saved from date" value={date} onChange={event => setDate(event.target.value)}/>
      <input aria-label="Filter tags" placeholder="Filter tags" value={tag} onChange={event => setTag(event.target.value)}/>
      <label><input type="checkbox" checked={favorite} onChange={event => setFavorite(event.target.checked)}/> Favorites</label>
      <button disabled={busy} onClick={() => void meaningSearch()}>Search by meaning</button>
      <button onClick={() => setGrid(!grid)}>{grid ? "List view" : "Grid view"}</button>
    </div>
    {error && <p className="form-error" role="alert">{error}</p>}
    <ItemList items={matching.map(({item}) => item)} open={open} grid={grid} suggestions={suggestions}/>
  </>
}

export function Ask({books, scope, open}: {books: Book[]; scope?: number; open: Open}) {
  const [answer,setAnswer] = useState<Answer | null>(null)
  return <><Heading text="Ask Your Book" main/><div className="stack">
    <div className="panel"><Form text="Find sources" submit={async data => {setAnswer(null);setAnswer(await api<Answer>("ask","POST",{
      question:fields(data,"question"),book:Number(data.get("book")) || null,
    }))}}>
      <label>Scope<select name="book" defaultValue={scope || ""}><option value="">All books and Inbox</option>
        {books.map(book => <option key={book.id} value={book.id}>{book.title}</option>)}</select></label>
      <label>Question<textarea name="question" required maxLength={800} placeholder="What did I save about…?"/></label>
    </Form></div>
    {answer && <section className="stack" aria-live="polite">
      <p>{answer.mode === "ollama" ? "Ollama answer" : answer.mode === "hosted" ? "Hosted model answer" : "Extractive answer"}</p>
      <p className="assistant-answer">{answer.answer || answer.message}</p>
      {answer.citations.map(citation => <article className="panel prose" key={`${citation.id}-${citation.page || 0}`}>
        <p>{citation.excerpt}</p><small>{provenance[citation.provenance] ?? citation.provenance}{citation.page ? ` · Page ${citation.page}` : ""}</small>{" "}
        <button onClick={() => open({type:"item",id:citation.id})}>{citation.title}</button>
      </article>)}
    </section>}
  </div></>
}
