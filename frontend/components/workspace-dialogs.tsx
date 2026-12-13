import { useEffect, useRef, useState } from "react"
import { api, encodeAttachment, fields, safeLink } from "./client"
import { icons } from "./bookshelf"
import { LibraryGuide } from "./account"
import { Dialog, Empty, Form } from "./primitives"
import { StudyPanel } from "./study-panel"
import { provenance } from "./types"
import type { Book, Brief, CaptureKind, Destination, Insights, Item, Library, Popup, Reference, Task } from "./types"

interface Controls {
  library: Library; destination: Destination; popup: Popup; open: (popup: Popup) => void
  close: () => void; changed: (message: string) => Promise<Library>; go: (to: Destination) => void
  signOut: () => void; pdfEnabled: boolean; guideFirstSource: () => void
}
type Saved = {id: number; duplicate?: boolean}
const captureNames = {link:"Link", note:"Note", photo:"Photo", pdf:"PDF"} as const
const templates = {"Placement Prep":"Track applications and interview practice.","Japan Trip":"Collect places to visit and travel plans.",
  Recipes:"Keep dishes, ingredients and cooking notes.","Fitness Routines":"Save workouts and training ideas.","Study Notes":"Collect sources and revision notes."}

function BookSelect({books, value}: {books: Book[]; value?: number | null}) {
  return <label>Book<select aria-label="Book" name="book" defaultValue={value || ""}>
    <option value="">Smart Inbox</option>{books.map(book => <option key={book.id} value={book.id}>{book.title}</option>)}
  </select></label>
}

function Capture({kind, controls}: {kind: CaptureKind; controls: Controls}) {
  const {library,destination,open,close,changed,pdfEnabled} = controls
  const upload = kind === "photo" || kind === "pdf"
  return <>
    <div className="toolbar" aria-label="Capture type">{(["link","note","photo",...(pdfEnabled ? ["pdf"] : [])] as CaptureKind[]).map(option =>
      <button className={kind === option ? "primary" : ""} key={option} aria-pressed={kind === option}
        onClick={() => open({type:"capture",kind:option})}>{captureNames[option]}</button>)}</div>
    <Form text="Save item" after={<a href="/capture/">Open offline capture</a>} submit={async data => {
      const file = data.get("attachment")
      const result = await api<Saved>("items","POST",{kind, book:Number(data.get("book")) || null,
        url:fields(data,"url"),title:fields(data,"title"),content:fields(data,"content"),
        provenance:fields(data,"provenance") || "note", attachment:file instanceof File ? await encodeAttachment(file) : "",
      })
      await changed(result.duplicate ? "Already in your library." : "Saved to your library.")
      if (result.duplicate) open({type:"item",id:result.id}); else close()
    }}>
      <BookSelect books={library.books.filter(book => !book.archived)} value={["book","travel"].includes(destination.page) ? destination.id : null}/>
      {kind === "link" && <label>URL<input name="url" type="url" maxLength={2048} required placeholder="https://…"/></label>}
      <label>Title<input name="title" maxLength={200}/></label>
      {upload && <label>{captureNames[kind]}<input name="attachment" type="file" accept={kind === "pdf" ? "application/pdf,.pdf" : "image/png,image/jpeg,image/webp"} required/></label>}
      {kind === "link" && <label>Source type<select name="provenance"><option value="caption">Caption or description</option><option value="transcript">User-provided transcript</option></select></label>}
      {kind !== "pdf" && <label>{kind === "note" ? "Note" : "Source text"}<textarea name="content" maxLength={30000} required={kind === "note"}/></label>}
    </Form>
  </>
}

function EditBook({controls, book}: {controls: Controls; book?: Book}) {
  const [title,setTitle] = useState(book?.title || "")
  const [description,setDescription] = useState(book?.description || "")
  const [travel,setTravel] = useState(!!book?.travel_destination)
  const [destination,setDestination] = useState(book?.travel_destination || "")
  return <Form text={book ? "Save changes" : "Create book"} submit={async data => {
    const result = await api<Saved>(book ? `books/${book.id}` : "books", book ? "PUT" : "POST",{
      title,description,color:fields(data,"color"),icon:fields(data,"icon") || (travel ? "travel" : ""),
      pinned:data.has("pinned"),archived:data.has("archived"),travel_destination:travel ? destination : undefined,
    })
    await controls.changed("Book saved.")
    controls.close();controls.go({page:travel ? "travel" : "book",id:book?.id ?? result.id})
  }} after={book && <button type="button" className="danger" onClick={() => controls.open({type:"delete",resource:"books",id:book.id})}>Delete book</button>}>
    {!book && <label>Starter template<select defaultValue="" onChange={event => {
      const name = event.target.value as keyof typeof templates
      if (name) {setTitle(name);setDescription(templates[name])}
      if (name === "Japan Trip") {setTravel(true);setDestination("Japan")}
    }}><option value="">Start from scratch</option>{Object.keys(templates).map(name => <option key={name}>{name}</option>)}</select></label>}
    <label>Title<input value={title} onChange={event => setTitle(event.target.value)} maxLength={100} required/></label>
    <label>Description<textarea value={description} onChange={event => setDescription(event.target.value)} maxLength={500}/></label>
    {!book?.travel_destination && <label><span><input type="checkbox" checked={travel} onChange={event => setTravel(event.target.checked)}/> Travel Book</span></label>}
    {travel && <label>Destination<input value={destination} onChange={event => setDestination(event.target.value)}
      maxLength={160} required placeholder="City, region, or route"/></label>}
    <label>Cover color<select name="color" defaultValue={book?.color || "rose"}>{["rose","blue","mint","sand"].map(color => <option key={color}>{color}</option>)}</select></label>
    <label>Book icon<select name="icon" defaultValue={book?.icon || ""}><option value="">Automatic</option>
      {Object.entries(icons).map(([name,glyph]) => <option value={name} key={name}>{glyph} {name}</option>)}</select></label>
    <label><span><input name="pinned" type="checkbox" defaultChecked={!!book?.pinned}/> Pin book</span></label>
    {book && <label><span><input name="archived" type="checkbox" defaultChecked={!!book.archived}/> Archive book</span></label>}
  </Form>
}

function EditItem({controls,item}: {controls: Controls; item: Item}) {
  const [message,setMessage] = useState("")
  const [busy,setBusy] = useState(false)
  const [revision,setRevision] = useState(0)
  const organize = controls.popup.type === "item" && !!controls.popup.organize
  const [editing,setEditing] = useState(organize)
  const editingFields = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (editing) editingFields.current?.querySelector<HTMLElement>(organize ? 'select[name="book"]' : 'input[name="title"]')?.focus()
  }, [editing,organize])
  const citation = controls.popup.type === "item" ? controls.popup.citation : undefined
  const link = safeLink(item.source_url || item.url)
  const authorized = ["Instagram","LinkedIn","YouTube"].includes(item.platform)
  async function action(kind: "retry" | "refresh" | "ocr") {
    setBusy(true);setMessage("")
    try {
      if (kind !== "refresh") await api(`items/${item.id}/${kind}`,"POST")
      await controls.changed(kind === "retry" ? "Extraction queued." : kind === "ocr" ? "Screenshot text extracted." : "Status refreshed.")
      setRevision(previous => previous + 1)
    } catch (issue) { setMessage(issue instanceof Error ? issue.message : "Unable to refresh the source.") }
    finally {setBusy(false)}
  }
  return <div className="stack reader-content">
    <p className="muted">{item.platform} · {provenance[item.provenance] || item.provenance}{item.job === "queued" ? " · Metadata queued" : item.job === "failed" ? " · Metadata unavailable" : ""}</p>
    <div className="actions reader-tools">
      {!editing && <button className="primary" onClick={() => setEditing(true)}>Edit item</button>}
      {link && <a className="btn" href={link} target="_blank" rel="noopener noreferrer">Open original source</a>}
      {item.kind === "pdf" && <a className="btn" href={`/api/items/${item.id}/attachment`} download>Download PDF</a>}
      <button onClick={() => controls.open({type:"insights",id:item.id})}>Item insights</button>
      {item.kind === "photo" && !item.ocr_text && <button disabled={busy} onClick={() => void action("ocr")}>Extract screenshot text</button>}
      {authorized && <button onClick={() => controls.open({type:"import",id:item.id})}>Import authorized source</button>}
      {item.job !== "ready" && <button disabled={busy} onClick={() => void action(item.job === "failed" ? "retry" : "refresh")}>{item.job === "failed" ? "Retry extraction" : "Refresh status"}</button>}
    </div>
    {message && <p className="form-error" role="alert">{message}</p>}
    {citation && <section className="reader-citation" aria-label="Cited passage">
      <h3>{citation.page ? `Cited passage · Page ${citation.page}` : "Cited passage"}</h3>
      <blockquote>{citation.excerpt}</blockquote>
    </section>}
    {!editing && <article className="reading-paper">
      {item.mime?.startsWith("image/") && <img src={`/api/items/${item.id}/attachment`} alt={item.title}/>}
      {item.kind === "pdf" && <h3>Extracted PDF text</h3>}
      {(item.content || item.metadata_description || item.summary) ? <div className="reader-text">{item.content || item.metadata_description || item.summary}</div> :
        <p className="muted">{item.kind === "pdf" ? "No text could be extracted. Download the original PDF to read it." : "No source text has been saved for this item."}</p>}
      {item.summary && item.summary !== item.content && <details className="reader-summary"><summary>Summary</summary><p>{item.summary}</p></details>}
    </article>}
    {editing && <Form key={revision} text="Save changes" submit={async data => {
      const extracted = item.kind === "pdf" || !!item.ocr_text
      const content = extracted ? item.content : fields(data,"content")
      const summary = fields(data,"summary")
      const update: Record<string,unknown> = {title:fields(data,"title"),tags:fields(data,"tags"),state:fields(data,"state"),
        book:Number(data.get("book")) || null,favorite:data.has("favorite")}
      if (content !== item.content) update.content = content
      if (!data.has("regenerate") && (content === item.content || summary !== item.summary)) update.summary = summary
      if (data.has("regenerate") && !extracted) update.content = content
      if (data.has("regenerate") && extracted) update.summary = item.content.split(/(?<=[.!?])\s+/).slice(0,3).join(" ").slice(0,650)
      if (fields(data,"provenance")) update.provenance = fields(data,"provenance")
      await api(`items/${item.id}`,"PATCH",update)
      await controls.changed("Item updated.");controls.close()
    }} after={<button type="button" className="danger" onClick={() => controls.open({type:"delete",resource:"items",id:item.id})}>Delete item</button>}>
      <div className="reader-edit-meta" ref={editingFields}>
      <label>Title<input name="title" maxLength={200} required defaultValue={item.title}/></label>
      <BookSelect books={controls.library.books} value={item.book}/>
      <label>Reading status<select name="state" defaultValue={item.state}>{["unread","read","done"].map(state => <option key={state}>{state}</option>)}</select></label>
      {item.kind === "link" && <label>Manual source type<select name="provenance" defaultValue=""><option value="">Keep current type</option>
        <option value="caption">Caption or description</option><option value="transcript">User-provided transcript</option></select></label>}
      </div>
      <label>Source text<textarea name="content" maxLength={30000} readOnly={item.kind === "pdf" || !!item.ocr_text} defaultValue={item.content}/></label>
      <label>Summary (local extracts or your text)<textarea name="summary" maxLength={10000} defaultValue={item.summary}/></label>
      {!item.content && <p className="muted">There’s no source text to summarize. Add a caption or transcript for this item.</p>}
      <label><span><input name="regenerate" type="checkbox"/> Regenerate from source text</span></label>
      <label>Tags<input name="tags" maxLength={250} defaultValue={item.tags}/></label>
      <label><span><input name="favorite" type="checkbox" defaultChecked={!!item.favorite}/> Favorite</span></label>
    </Form>}
  </div>
}

function ImportSource({controls,item}: {controls: Controls; item: Item}) {
  const field = ({
    YouTube:"Caption track ID (optional)",Instagram:"Authorized media ID",LinkedIn:"LinkedIn API version (YYYYMM)",
  } as Record<string,string>)[item.platform]
  return <Form text="Import source" submit={async data => {
    await api(`items/${item.id}/import-source`,"POST",{token:fields(data,"token"),reference:fields(data,"reference")})
    await controls.changed("Authorized source imported.");controls.open({type:"item",id:item.id})
  }}>
    <p className="muted">This replaces the saved source text and summary. The token is sent to {item.platform} for this request.</p>
    <label>Access token<input name="token" type="password" required autoComplete="off" maxLength={4096}/></label>
    <label>{field}<input name="reference" required={item.platform !== "YouTube"} maxLength={240}/></label>
  </Form>
}

function EditTask({controls,task,suggestion}: {
  controls: Controls; task?: Task; suggestion?: {title: string; due: string | null}
}) {
  return <Form text={suggestion ? "Create task" : "Save task"} submit={async data => {
    await api(task ? `tasks/${task.id}` : "tasks",task ? "PUT" : "POST",{
      title:fields(data,"title"),due:fields(data,"due") || null,done:!!task?.done,priority:fields(data,"priority"),
    })
    await controls.changed("Task saved.");controls.close()
  }} after={task && <button type="button" className="danger" onClick={() => controls.open({type:"delete",resource:"tasks",id:task.id})}>Delete task</button>}>
    <label>Task<input name="title" maxLength={200} required defaultValue={task?.title || suggestion?.title}/></label>
    <label>Due date<input type="date" name="due" defaultValue={task?.due || suggestion?.due || ""}/></label>
    <label>Priority<select aria-label="Priority" name="priority" defaultValue={task?.priority || "normal"}>
      <option value="low">Low</option><option value="normal">Normal</option><option value="high">High</option>
    </select></label>
  </Form>
}

function FetchPanel<T>({path, method = "GET", children}: {path: string; method?: string; children: (data: T) => React.ReactNode}) {
  const [state,setState] = useState<{data?: T; error?: string}>({})
  useEffect(() => {
    let active = true
    api<T>(path,method).then(data => {if (active) setState({data})},
      error => {if (active) setState({error:error.message})})
    return () => {active = false}
  }, [path,method])
  if (state.error) return <p className="form-error" role="alert">{state.error}</p>
  if (!state.data) return <p role="status">Loading source details…</p>
  return <>{children(state.data)}</>
}

function ReferenceList({title,rows,onClick}: {title: string; rows: Reference[]; onClick: (id: number) => void}) {
  return rows.length ? <section><h3>{title}</h3><div className="actions">
    {rows.map(row => <button key={row.id} onClick={() => onClick(row.id)}>{row.title}</button>)}
  </div></section> : null
}

function InsightPanel({controls,item}: {controls: Controls; item: Item}) {
  const [error,setError] = useState("")
  const [moving,setMoving] = useState(false)
  return <FetchPanel<Insights> path={`items/${item.id}/insights`} method="POST">{insight => {
    const link = safeLink(insight.source.url)
    return <div className="stack">
      <p className="muted">{insight.mode === "extractive" ? "Extractive analysis" : insight.mode === "ollama" ? "Ollama analysis" : "Hosted model analysis"}
        {" · "}{provenance[insight.source.type] || insight.source.type}</p>
      {link && <a href={link} target="_blank" rel="noopener noreferrer">Open source</a>}
      <p className="prose">{insight.summary || "Add source text to analyze this item."}</p>
      {insight.detailed && <details><summary>Detailed summary</summary><p className="prose">{insight.detailed}</p></details>}
      {insight.takeaways.length > 0 && <ul>{insight.takeaways.map((line,index) => <li key={index}>{line}</li>)}</ul>}
      {!!insight.tags.length && <p>Suggested tags: {insight.tags.join(", ")}</p>}
      {error && <p className="form-error" role="alert">{error}</p>}
      {!moving && <ReferenceList title="Suggested books" rows={insight.books} onClick={async id => {
        setMoving(true);setError("")
        try {await api(`items/${item.id}`,"PATCH",{book:id});await controls.changed("Moved to book.");controls.close()}
        catch (issue) {setError(issue instanceof Error ? issue.message : "Unable to move this item.")}
        finally {setMoving(false)}
      }}/>}
      <ReferenceList title="Possible duplicate saves" rows={insight.duplicates} onClick={id => controls.open({type:"item",id})}/>
      <ReferenceList title="Related saves" rows={insight.related} onClick={id => controls.open({type:"item",id})}/>
      {!!insight.suggestions.length && <section><h3>Suggested tasks</h3>
        {insight.suggestions.map((suggestion,index) => <p key={index}><button onClick={() => controls.open({type:"task",suggestion})}>
          {suggestion.title}{suggestion.due ? " · "+suggestion.due : ""}</button></p>)}
      </section>}
      <button onClick={() => controls.open({type:"item",id:item.id})}>Back to item</button>
    </div>
  }}</FetchPanel>
}

const deletion = {items:["item","Its source and attachment will be removed."],books:["book","Its saved items will move to Smart Inbox."],
  tasks:["task","This task will be permanently removed."],account:["account","Your books, saves and tasks will be permanently removed."]}

export function WorkspaceDialog(controls: Controls) {
  const {popup,library,close,open} = controls
  const id = "id" in popup ? popup.id : undefined
  const book = library.books.find(entry => entry.id === id)
  const item = library.items.find(entry => entry.id === id)
  const task = library.tasks.find(entry => entry.id === id)
  let title: string, content: React.ReactNode
  if (popup.type === "onboarding") {
    const hasBooks = library.books.some(entry => !entry.archived)
    title = "Make CLEO yours"
    content = <LibraryGuide hasBooks={hasBooks} close={close} start={() => {
      if (!library.items.length) controls.guideFirstSource()
      open(hasBooks ? {type:"capture",kind:"link"} : {type:"book"})
    }}/>
  } else if (popup.type === "capture") {
    title = "Add to your library";content = <Capture kind={popup.kind} controls={controls}/>
  } else if (popup.type === "book") {
    title = book ? "Edit book" : "New book";content = <EditBook controls={controls} book={book}/>
  } else if (popup.type === "task") {
    title = popup.suggestion ? "Review suggested task" : task ? "Edit task" : "New task"
    content = <EditTask controls={controls} task={task} suggestion={popup.suggestion}/>
  } else if (popup.type === "delete") {
    const [name, description] = deletion[popup.resource]
    title = `Delete ${name}?`
    content = <Form text="Delete" submit={async () => {
      await api(popup.resource+(id ? "/"+id : ""),"DELETE")
      if (popup.resource === "account") controls.signOut()
      else {await controls.changed("Deleted.");close();if (popup.resource === "books") controls.go({page:"books"})}
    }} after={<button type="button" onClick={close}>Cancel</button>}><p>{description}</p></Form>
  } else if (popup.type === "study" && book) {
    title = "Study practice"
    content = <StudyPanel book={book.id} reviewDays={library.review_days ?? [1,3,7]}
      openSource={citation => {
        const source = library.items.find(entry => entry.id === citation.id)
        if (source) open({type:"item",id:citation.id,citation:{...citation,provenance:source.provenance}})
      }}/>
  } else if (popup.type === "brief" && book) {
    title = book.title + " brief"
    content = <FetchPanel<Brief> path={`books/${book.id}/brief`}>{brief => <div className="stack">
      <p>{brief.total} saved · {brief.unread} unread · {brief.completed} done</p>
      <p>{brief.themes.length ? "Themes from saved text: "+brief.themes.join(", ") : "Save a note or article to identify themes."}</p>
      <ReferenceList title="Recent saves" rows={brief.recent} onClick={id => open({type:"item",id})}/>
    </div>}</FetchPanel>
  } else if (popup.type === "insights" && item) {
    title = "Item insights";content = <InsightPanel controls={controls} item={item}/>
  } else if (popup.type === "import" && item) {
    title = "Import authorized source";content = <ImportSource controls={controls} item={item}/>
  } else if (item) {
    title = item.title;content = <EditItem controls={controls} item={item}/>
  } else {
    title = "Item unavailable";content = <Empty>This item could not be found in your library.</Empty>
  }
  return <Dialog title={title} close={close} className={popup.type === "item" && item ? "reader-dialog" :
    popup.type === "study" ? "study-dialog" : popup.type === "onboarding" ? "guide-dialog" : undefined}>{content}</Dialog>
}
