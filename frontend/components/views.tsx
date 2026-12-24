import { useState } from "react"
import { fields } from "./client"
import { Bookshelf } from "./bookshelf"
import { Empty, Form, Heading } from "./primitives"
import type { Destination, Item, Library, Popup, Reference, Task } from "./types"
import { provenance } from "./types"

type Open = (popup: Popup) => void
export type ReviewAction = "done" | "snooze" | "dismiss"
type Review = (id: number, action: ReviewAction) => Promise<void>
type Toggle = (task: Task, done: boolean) => Promise<void>

export function ItemList({items, open, review, grid = false, suggestions, empty = "No saved items match these filters."}: {
  items: Item[]; open: Open; review?: Review; grid?: boolean; suggestions?: Record<number,Reference>; empty?: string
}) {
  const [pending,setPending] = useState<number | null>(null)
  async function complete(id: number, action: ReviewAction) {
    if (!review || pending !== null) return
    setPending(id)
    try {await review(id,action)}
    finally {setPending(null)}
  }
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
      {review ? <div className="actions review-actions" aria-label={`Review actions for ${item.title}`}>
        <button disabled={pending !== null} onClick={() => void complete(item.id,"snooze")}>Snooze</button>
        <button disabled={pending !== null} onClick={() => void complete(item.id,"dismiss")}>Dismiss</button>
        <button className="primary" disabled={pending !== null} onClick={() => void complete(item.id,"done")}>Done</button>
      </div> :
        <span className="pill">{item.state}</span>}
    </article>)}
  </div>
}

export function Tasks({rows, open, toggle}: {rows: Task[]; open: Open; toggle: Toggle}) {
  const [pending,setPending] = useState<number | null>(null)
  const today = localDate()
  async function complete(task: Task, done: boolean) {
    if (pending !== null) return
    setPending(task.id)
    try {await toggle(task,done)}
    finally {setPending(null)}
  }
  if (!rows.length) return <Empty>No tasks yet.</Empty>
  return <div className="list task-list">{rows.map(task => <div key={task.id} className={`row task-row ${task.done ? "task-complete" : ""}`}>
    <input type="checkbox" disabled={pending !== null} checked={!!task.done} onChange={event => void complete(task,event.target.checked)}
      aria-label={"Complete "+task.title}/>
    <div className="row-data"><button onClick={() => open({type:"task",id:task.id})}>{task.title}</button>
      {task.due ? <small className={`task-deadline ${!task.done && task.due < today ? "overdue" : ""}`}>
        {!task.done && task.due < today && "Overdue · "}
        <time dateTime={task.due}>{task.due === today ? "Today" : new Date(task.due+"T00:00:00").toLocaleDateString(undefined,{day:"numeric",month:"short",year:"numeric"})}</time>
      </small> : <small>No due date</small>}</div>
    {task.priority && task.priority !== "normal" && <span className={`pill task-priority priority-${task.priority}`}>{task.priority} priority</span>}
  </div>)}</div>
}

function localDate(now = new Date()) {
  return [now.getFullYear(),now.getMonth()+1,now.getDate()].map(value => String(value).padStart(2,"0")).join("-")
}

function focusTasks(tasks: Task[], date: string) {
  return tasks.filter(task => !task.done && (task.priority === "high" || !!task.due && task.due <= date))
    .sort((a,b) => (a.due || "9999").localeCompare(b.due || "9999"))
}

export function TaskWorkspace({rows, open, toggle}: {rows: Task[]; open: Open; toggle: Toggle}) {
  const [filter,setFilter] = useState("open")
  const [priority,setPriority] = useState("")
  const remaining = rows.filter(task => !task.done).length
  const visible = rows.filter(task => (filter === "all" || (filter === "done" ? task.done : !task.done)) &&
    (!priority || (task.priority ?? "normal") === priority))
  return <div className="planning-workspace">
    <Heading text="Tasks" main action={<button className="primary" onClick={() => open({type:"task"})}>+ New task</button>}/>
    <p className="muted">{remaining} open · {rows.length-remaining} completed</p>
    <div className="task-filters">
      <div className="actions" role="group" aria-label="Filter tasks by completion">
        {[["open","Open"],["done","Completed"],["all","All tasks"]].map(([value,label]) =>
          <button key={value} aria-pressed={filter === value} onClick={() => setFilter(value)}>{label}</button>)}
      </div>
      <label>Priority <select value={priority} onChange={event => setPriority(event.target.value)}>
        <option value="">Any priority</option><option value="high">High</option><option value="normal">Normal</option><option value="low">Low</option>
      </select></label>
    </div>
    {visible.length ? <Tasks rows={visible} open={open} toggle={toggle}/> :
      <Empty>{rows.length ? "No tasks match these filters." : "Add a task to keep track of your next step."}</Empty>}
  </div>
}

function canReview(item: Item) {
  return item.state !== "done" && (item.state === "unread" || item.favorite) && item.review_step < 3
}

export function reviewItems(items: Item[]) {
  return items.filter(item => canReview(item) && item.review_at <= Date.now()/1000)
}

export function DailyWorkspace({library, open, toggle, review}: {library: Library; open: Open; toggle: Toggle; review: Review}) {
  const now = new Date()
  const date = localDate(now)
  const due = reviewItems(library.items)
  const focus = focusTasks(library.tasks,date)
  const completed = library.items.filter(item => item.state === "done").length
  const total = library.items.length
  const next = library.items.filter(item => canReview(item) && item.review_at > now.getTime()/1000)
    .sort((a,b) => a.review_at-b.review_at)[0]
  return <div className="planning-workspace daily-workspace">
    <header className="daily-intro">
      <div><time dateTime={date}>{now.toLocaleDateString(undefined,{weekday:"long",month:"long",day:"numeric"})}</time>
        <h1>Daily Review</h1><p>{library.user.name.split(" ")[0]}, here’s what’s ready for your attention.</p></div>
      <div className="daily-numbers"><span>{due.length} due for review</span>
        <span>{focus.length} focus {focus.length === 1 ? "task" : "tasks"}</span></div>
    </header>
    <div className="daily-columns">
      <section className="stack"><Heading text="Due for review"/>
        <ItemList items={due} open={open} review={review} empty="You’re caught up for today."/>
        {next && <p className="muted">Next scheduled review {new Date(next.review_at*1000).toLocaleDateString(undefined,{month:"short",day:"numeric"})}</p>}
      </section>
      <div className="stack">
        <section className="reading-progress panel">
          <h2>Reading progress</h2>
          <p>{completed} of {total} saved items complete</p>
          {total > 0 && <progress aria-label="Library reading completion" max={total} value={completed}/>}
        </section>
        <section className="stack"><Heading text="Daily Focus"/>
          {focus.length ? <Tasks rows={focus} open={open} toggle={toggle}/> : <Empty>No overdue, due today, or high-priority tasks.</Empty>}
        </section>
      </div>
    </div>
  </div>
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
  const date = localDate(now)
  const focus = focusTasks(tasks,date).slice(0,3)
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
      <section><Heading text="Daily Focus" action={<button onClick={() => go({page:"review"})}>Daily overview</button>}/>
        {focus.length ? <Tasks rows={focus} open={open} toggle={toggle}/> : <Empty>No overdue, due today, or high-priority tasks.</Empty>}</section>
      <section><Heading text="Today’s review" action={<button onClick={() => go({page:"review"})}>Open</button>}/>
        <ItemList items={reviewItems(items).slice(0,3)} open={open} empty="You’re caught up for today."/></section>
      <section><Heading text="Upcoming tasks" action={<button onClick={() => go({page:"tasks"})}>View tasks</button>}/>
        <Tasks rows={upcoming} open={open} toggle={toggle}/></section>
    </div></div>
  </div>
}
