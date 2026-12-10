import { useEffect, useRef, useState } from "react"
import { api, download, fields } from "./client"
import { icons } from "./bookshelf"
import { Empty, Form, Heading } from "./primitives"
import { provenance } from "./types"
import type { Answer, Book, Destination, Item, Popup, Reference } from "./types"

type Open = (popup: Popup) => void
type ItemUpdate = Partial<Pick<Item, "favorite" | "state">>
const platforms: Record<string,string> = {YouTube:"▶",Instagram:"◎",LinkedIn:"in",Web:"↗",Note:"≡",Photo:"▨",PDF:"▧"}
const states = {unread:"Unread",read:"Reading",done:"Done"} as const

function Entry({item, suggestion, open, update}: {
  item: Item; suggestion?: Reference; open: Open; update: (id: number, changes: ItemUpdate) => Promise<void>
}) {
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState("")
  const [imageFailed,setImageFailed] = useState(false)
  const attachment = item.thumbnail_mime ? "thumbnail" : item.mime?.startsWith("image/") ? "attachment" : ""
  const hasImage = Boolean(attachment) && !imageFailed
  const text = item.summary || item.content || item.metadata_description
  const tags = item.tags.split(",").map(tag => tag.trim()).filter(Boolean)
  async function save(changes: ItemUpdate) {
    setBusy(true);setError("")
    try { await update(item.id, changes) }
    catch (issue) { setError(issue instanceof Error ? issue.message : "Could not update the saved item.") }
    finally { setBusy(false) }
  }
  return <article className="knowledge-entry">
    <div className={`entry-media entry-${item.kind}${hasImage ? "" : " entry-icon"}`} aria-hidden="true">
      {hasImage ?
        <img src={"/api/items/" + item.id + "/" + attachment} loading="lazy" alt="" onError={() => setImageFailed(true)}/> :
        <span>{platforms[item.platform] || "↗"}</span>}
    </div>
    <div className="entry-copy">
      <p className="entry-source">{item.platform} <span>· {provenance[item.provenance] ?? item.provenance}</span></p>
      <h2><button className="entry-title" onClick={() => open({type:"item",id:item.id})}>{item.title}</button></h2>
      {text && <p className="entry-preview">{text}</p>}
      {tags.length > 0 && <ul className="entry-tags" aria-label="Tags">{tags.slice(0,4).map((tag,index) => <li key={index}>{tag}</li>)}
        {tags.length > 4 && <li>+{tags.length - 4} more</li>}</ul>}
      {item.job !== "ready" && <p className="entry-source">{item.job === "queued" ? "Metadata queued" : "Metadata unavailable"}</p>}
      {suggestion && <p className="entry-source">Suggested book: {suggestion.title}</p>}
      {error && <p className="form-error" role="alert">{error}</p>}
    </div>
    <div className="entry-actions">
      <div className="entry-state">
        <select aria-label={"Reading status for " + item.title} value={item.state} disabled={busy}
          onChange={event => void save({state:event.target.value as Item["state"]})}>
          {Object.entries(states).map(([value,label]) => <option key={value} value={value}>{label}</option>)}
        </select>
      </div>
      <button type="button" className="entry-star" aria-label={"Favorite " + item.title} aria-pressed={Boolean(item.favorite)}
        disabled={busy} onClick={() => void save({favorite:!item.favorite})}>{item.favorite ? "★" : "☆"}</button>
      <button type="button" onClick={() => open({type:"item",id:item.id,organize:true})} aria-label={"Organize " + item.title}>Organize</button>
    </div>
  </article>
}

export function Browse({items, book, title, inbox, go, open, focusSearch, update}: {
  items: Item[]; book?: Book; title: string; inbox: boolean; go: (target: Destination) => void;
  open: Open; focusSearch: boolean; update: (id: number, changes: ItemUpdate) => Promise<void>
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
  const [pending,setPending] = useState<string | null>(null)
  const [error,setError] = useState<{query: string; message: string} | null>(null)
  const [suggestions,setSuggestions] = useState<Record<number,Reference>>({})
  const search = useRef<HTMLInputElement>(null)
  const searchVersion = useRef(0)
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
  const semantic = meaning?.query === query ? new Map(meaning.ids.map((id,index) => [id,index])) : null
  const filterCount = [platform,status,sort,date,tag,favorite].filter(Boolean).length
  const cutoff = date ? new Date(date + "T00:00:00").getTime() : 0
  const matching = items.flatMap(item => {
    if ((platform && item.platform !== platform) || (status && item.state !== status) ||
      (favorite && !item.favorite) || (tag && !item.tags.toLowerCase().includes(tag.toLowerCase())) ||
      (date && item.created * 1000 < cutoff)) return []
    if (semantic) return semantic.has(item.id) ? [{item,relevance:0}] : []
    if (!words.length) return [{item,relevance:0}]
    const sources = [item.title,item.content,item.ocr_text ?? "",item.summary,item.tags,item.url ?? ""].map(value => value.toLowerCase())
    return words.every(word => sources.some(value => value.includes(word))) ?
      [{item,relevance:words.reduce((sum,word) => sum + Number(sources[0].includes(word)),0)}] : []
  })
  matching.sort((a,b) => semantic ? semantic.get(a.item.id)! - semantic.get(b.item.id)! :
    sort === "old" ? a.item.created - b.item.created || a.item.id - b.item.id :
    sort === "relevance" ? b.relevance - a.relevance :
    sort === "favorite" ? Number(b.item.favorite) - Number(a.item.favorite) : 0)
  async function meaningSearch() {
    if (!query.trim()) { search.current?.focus(); return }
    const version = ++searchVersion.current
    setPending(query);setError(null)
    try {
      const result = await api<{ids:number[]}>("search","POST",{question:query,book:book?.id ?? null,inbox_only:inbox})
      if (version === searchVersion.current) setMeaning({query,ids:result.ids})
    } catch (issue) {
      if (version === searchVersion.current) setError({query,message:issue instanceof Error ? issue.message : "Search failed."})
    } finally {
      if (version === searchVersion.current) setPending(null)
    }
  }
  function keywordSearch() {
    searchVersion.current++
    setMeaning(null);setPending(null);setError(null)
  }
  function resetFilters() {
    setPlatform("");setStatus("");setSort("");setDate("");setTag("");setFavorite(false)
  }
  function markdown() {
    if (!book) return
    download("cleo-notes-book.md", [`# ${book.title}`,book.description,
      ...items.map(item => [`## ${item.title}`,item.url,item.summary,item.content].filter(Boolean).join("\n\n"))].join("\n\n"),"text/markdown")
  }
  const completed = book ? items.filter(item => item.state === "done").length : 0
  const add = <button className="primary" onClick={() => open({type:"capture",kind:"link"})}>+ Add item</button>
  return <div className="knowledge-workspace">
    {book ? <section className="book-interior">
      <div className={`mini-cover shelf-${book.color}`} aria-hidden="true">
        <span>{icons[book.icon as keyof typeof icons] || icons.pages}</span>
      </div>
      <div className="book-description">
        <h1>{title}</h1>
        {book.description && <p>{book.description}</p>}
        <div className="book-progress">
          <span>{items.length} saved</span>
          {items.length > 0 && <><span>{completed} completed</span>
            <progress aria-label="Book completion" max={items.length} value={completed}/></>}
        </div>
      </div>
      <button className="book-edit" onClick={() => open({type:"book",id:book.id})}>Edit book</button>
    </section> : <div className="knowledge-heading">
      <Heading text={title} main action={add}/>
      <p className="muted">{inbox ? "Review and file saves that are waiting for a book." : "Search and organize the sources you’ve kept."}</p>
    </div>}
    {book && <nav className="book-tools" aria-label="Book tools">
      {add}
      {book.travel_destination && <button onClick={() => go({page:"travel",id:book.id})}>Travel planner</button>}
      <button onClick={() => open({type:"brief",id:book.id})}>Book Brief</button>
      <button onClick={() => open({type:"study",id:book.id})}>Study practice</button>
      <button onClick={() => go({page:"ask",id:book.id})}>Ask this book</button>
      <button onClick={markdown}>Export Markdown</button>
      <button onClick={() => window.print()}>Print / PDF</button>
    </nav>}
    <section className="knowledge-find" aria-label="Search and filter saved items">
      <div className="find-controls">
        <input ref={search} type="search" aria-label="Search saved items" value={query} placeholder="Search titles, text and tags"
          onChange={event => {setQuery(event.target.value);keywordSearch()}}/>
        <button type="button" aria-pressed={!semantic && pending === null} onClick={() => {keywordSearch();search.current?.focus()}}>Keyword</button>
        <button type="button" aria-pressed={!!semantic} disabled={pending !== null} onClick={() => void meaningSearch()}>Search by meaning</button>
      </div>
      <div className="find-options">
        <p className="find-status" role="status">{pending === query ? "Finding related sources…" :
          `${matching.length} ${matching.length === 1 ? "result" : "results"}${query.trim() ? semantic ? " by meaning" : " by keyword" : ""}`}</p>
        <details className="filters" onKeyDown={event => {
          if (event.key === "Escape" && event.currentTarget.open) {
            event.currentTarget.open = false
            event.currentTarget.querySelector("summary")?.focus()
          }
        }}>
          <summary>Filters{filterCount ? " (" + filterCount + ")" : ""}</summary>
          <div className="filter-fields">
            <label>Platform<select value={platform} onChange={event => setPlatform(event.target.value)}><option value="">All platforms</option>
              {[...new Set(items.map(item => item.platform))].sort().map(value => <option key={value}>{value}</option>)}</select></label>
            <label>Reading status<select value={status} onChange={event => setStatus(event.target.value)}><option value="">Any status</option>
              {Object.entries(states).map(([value,label]) => <option key={value} value={value}>{label}</option>)}</select></label>
            <label>Sort<select value={sort} onChange={event => setSort(event.target.value)}><option value="">Newest</option>
              <option value="old">Oldest</option><option value="relevance">Relevance</option><option value="favorite">Favorites first</option></select></label>
            <label>Saved from date<input type="date" value={date} onChange={event => setDate(event.target.value)}/></label>
            <label>Tags<input value={tag} onChange={event => setTag(event.target.value)}/></label>
            <label className="filter-check"><input type="checkbox" checked={favorite} onChange={event => setFavorite(event.target.checked)}/> Favorites</label>
            {filterCount > 0 && <button onClick={resetFilters}>Clear filters</button>}
          </div>
        </details>
        <button type="button" onClick={() => setGrid(!grid)}>{grid ? "List view" : "Grid view"}</button>
      </div>
      {error?.query === query && <p className="form-error" role="alert">{error.message} Keyword search is available.</p>}
    </section>
    {matching.length > 0 ? <div className={`knowledge-results ${grid ? "knowledge-grid" : ""}`} aria-busy={pending === query}>
      {matching.map(({item}) => <Entry key={item.id} item={item} suggestion={suggestions[item.id]} open={open} update={update}/>)}
    </div> : pending === query ? <Empty>Looking for saved sources related to your search.</Empty> :
      <div className="knowledge-empty"><Empty>
        <strong>{items.length ? "No saved items match these filters." : inbox ? "Your inbox is clear" : "No saved items yet"}</strong>
        <p>{items.length ? "Try a different query or clear the filters." : inbox ? "New saves without a book will appear here." : "Add a link, note, image or PDF to get started."}</p>
        {items.length > 0 && <button onClick={() => {setQuery("");keywordSearch();resetFilters()}}>Reset search</button>}
      </Empty></div>}
  </div>
}

const starters = ["What themes connect my sources?", "What did I save about…?", "Which sources should I revisit?"]

export function Ask({books, scope, open}: {books: Book[]; scope?: number; open: Open}) {
  const [question,setQuestion] = useState("")
  const [turns,setTurns] = useState<{question: string; scope: string; answer: Answer}[]>([])
  const questionField = useRef<HTMLTextAreaElement>(null)
  const latest = useRef<HTMLHeadingElement>(null)
  useEffect(() => { if (turns.length) latest.current?.focus() }, [turns.length])
  return <div className="research-workspace knowledge-workspace">
    <div className="research-intro">
      <h1>Ask Your Book</h1>
      <p>Find answers and supporting excerpts in your saved sources.</p>
    </div>
    <div className="research-thread" aria-label="Research history">
      {turns.map((turn,index) => <article className="research-turn" key={index}>
        <div className="research-question"><small>{turn.scope}</small>
          <h2 ref={index === turns.length - 1 ? latest : undefined} tabIndex={-1}>{turn.question}</h2></div>
        <section className="research-answer" aria-label="Answer">
          <p className="answer-mode">{!turn.answer.citations.length && !turn.answer.answer ? "No answer found" :
            turn.answer.mode === "ollama" ? "AI-generated · local Ollama" :
            turn.answer.mode === "hosted" ? "AI-generated · hosted model" : "Extractive answer"}</p>
          <p className="answer-text">{turn.answer.answer || turn.answer.message}</p>
          {turn.answer.citations.length > 0 && <div className="research-sources">
            <h3>Sources</h3>
            {turn.answer.citations.map(citation => <article className="research-source" key={`${citation.id}-${citation.page || 0}`}>
              <button onClick={() => open({type:"item",id:citation.id,citation})}>{citation.title}</button>
              <small>{provenance[citation.provenance] ?? citation.provenance}{citation.page ? ` · Page ${citation.page}` : ""}</small>
              <blockquote>{citation.excerpt}</blockquote>
            </article>)}
          </div>}
        </section>
      </article>)}
    </div>
    <section className="question-composer" aria-label="Question composer">
      <Form text="Find sources" submit={async data => {
        const submitted = fields(data,"question").trim()
        if (!submitted) throw new Error("Enter a question about your sources.")
        const book = Number(data.get("book")) || null
        const label = books.find(entry => entry.id === book)?.title ?? "All books and Inbox"
        const answer = await api<Answer>("ask","POST",{question:submitted,book})
        setTurns(previous => [...previous,{question:submitted,scope:label,answer}])
        setQuestion(current => current === fields(data,"question") ? "" : current)
      }}>
        <label>Scope<select name="book" defaultValue={scope || ""}><option value="">All books and Inbox</option>
          {books.map(book => <option key={book.id} value={book.id}>{book.title}</option>)}</select></label>
        <label>Question<textarea ref={questionField} name="question" required maxLength={800} value={question}
          aria-describedby="question-scope-help" onChange={event => setQuestion(event.target.value)} placeholder="What did I save about…?"/></label>
        <p className="composer-help" id="question-scope-help">Each question searches the selected scope independently.</p>
      </Form>
      {turns.length === 0 && <div className="question-starters" aria-label="Suggested questions">{starters.map(starter =>
        <button key={starter} onClick={() => {setQuestion(starter);questionField.current?.focus()}}>{starter}</button>)}</div>}
      <p className="visually-hidden" aria-live="polite">{turns.length > 0 ? `${turns.length} research ${turns.length === 1 ? "answer" : "answers"} available.` : ""}</p>
    </section>
  </div>
}
