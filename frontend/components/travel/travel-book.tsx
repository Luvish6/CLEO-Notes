import { useEffect, useState } from "react"
import { api, fields, safeLink } from "../client"
import { Dialog, Empty, Form, Heading } from "../primitives"
import type { Book, Destination, Popup } from "../types"
import { Itinerary } from "./itinerary"
import { TravelMap } from "./travel-map"
import { categories } from "./types"
import type { Category, Day, Evidence, Place, Suggestion, TravelData } from "./types"

type View = "Places" | "Map" | "Itinerary"
type Edit = {place?: Place; suggestion?: Suggestion}

function Source({evidence,open}: {evidence: Evidence; open: (popup: Popup) => void}) {
  if (!evidence.item) return null
  const link = safeLink(evidence.source_url)
  return <div className="travel-citation">
    {evidence.excerpt && <blockquote>{evidence.excerpt}</blockquote>}
    <div className="actions">
      <button onClick={() => open({type:"item",id:evidence.item!})}>{evidence.source_title || "Saved source"}</button>
      {link && <a href={link} rel="noreferrer" target="_blank">Original link</a>}
    </div>
  </div>
}

function PlaceEditor({edit,save,close}: {edit: Edit; save: (data: FormData) => Promise<void>; close: () => void}) {
  return <Dialog title={edit.place ? "Edit place" : edit.suggestion ? "Confirm suggested place" : "Add a place"} close={close}>
    <Form text={edit.place ? "Save changes" : "Save place"} submit={save}>
      <label>Place name<input name="name" defaultValue={edit.place?.name ?? edit.suggestion?.name ?? ""} maxLength={160} required/></label>
      <label>Category<select name="category" aria-label="Place category" defaultValue={edit.place?.category ?? edit.suggestion?.category ?? "attractions"}>
        {Object.entries(categories).map(([key,label]) => <option value={key} key={key}>{label}</option>)}
      </select></label>
      <label>Notes<textarea name="notes" defaultValue={edit.place?.notes ?? ""} maxLength={2000}/></label>
      <label>Personal rating<select name="rating" aria-label="Personal rating" defaultValue={edit.place?.rating ?? ""}>
        <option value="">Unrated</option>{[1,2,3,4,5].map(rating => <option key={rating} value={rating}>{rating} out of 5</option>)}
      </select></label>
      <label>OpenStreetMap reference<input name="map_reference" type="url" maxLength={600} defaultValue={edit.place?.map_reference ?? ""}
        placeholder="https://www.openstreetmap.org/…"/></label>
      <p className="muted">Optional. Paste a node URL or an OpenStreetMap share link with a marker. <a href="https://www.openstreetmap.org/" target="_blank" rel="noreferrer">Open OpenStreetMap</a></p>
      <label><span><input name="confirm_pin" type="checkbox"/> I checked that the shared marker points to this place</span></label>
      <label><span><input name="visited" type="checkbox" defaultChecked={!!edit.place?.visited}/> Visited</span></label>
    </Form>
  </Dialog>
}

export function TravelBook({book,go,open}: {book: Book; go: (target: Destination) => void; open: (popup: Popup) => void}) {
  const [view,setView] = useState<View>("Places")
  const [data,setData] = useState<TravelData | null>(null)
  const [edit,setEdit] = useState<Edit | null>(null)
  const [remove,setRemove] = useState<Place | null>(null)
  const [filter,setFilter] = useState<Category | "">("")
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState("")
  const [message,setMessage] = useState("")
  const path = `books/${book.id}/travel`
  useEffect(() => {
    let mounted = true
    api<TravelData>(path).then(result => {if (mounted) setData(result)}, failure => {
      if (mounted) setError(failure.message)
    })
    return () => {mounted = false}
  }, [path])
  async function refresh() {setData(await api<TravelData>(path))}
  async function run(action: () => Promise<void>) {
    setBusy(true);setError("");setMessage("")
    try {await action()}
    catch (failure) {setError(failure instanceof Error ? failure.message : "The change could not be saved.")}
    finally {setBusy(false)}
  }
  async function savePlan(days: Day[]) {
    if (!data || busy) throw new Error("An itinerary update is already in progress.")
    setBusy(true)
    try {await api(path+"/itinerary","PUT",{days,revision:data.revision});await refresh();setMessage("Itinerary updated.")}
    finally {setBusy(false)}
  }
  const places = data?.places.filter(place => !filter || filter === place.category) ?? []
  return <div className="travel-workspace">
    <header className={`travel-cover travel-cover-${book.color}`}>
      <div className="travel-cover-copy">
        <span className="travel-cover-label">Travel Book</span>
        <h1>{book.title}</h1><p className="travel-destination">{book.travel_destination}</p>
        {book.description && <p className="travel-cover-description">{book.description}</p>}
      </div>
      <div className="travel-cover-actions actions">
        <button onClick={() => go({page:"book",id:book.id})}>Saved sources</button>
        <button onClick={() => open({type:"book",id:book.id})}>Edit book</button>
      </div>
    </header>
    <nav className="travel-nav" aria-label="Travel planner">
      {(["Places","Map","Itinerary"] as View[]).map(name => <button key={name} aria-current={view === name ? "page" : undefined}
        onClick={() => setView(name)}>{name}</button>)}
    </nav>
    {error && <div className="travel-feedback"><p role="alert" className="form-error">{error}</p>
      <button disabled={busy} onClick={() => void run(refresh)}>Refresh planner</button></div>}
    {message && <p className="travel-feedback muted" role="status">{message}</p>}
    {!data && !error && <p role="status">Loading your travel planner…</p>}
    {data && view === "Places" && <div className="travel-places-panel">
      <section className="stack">
        <Heading text="Saved places" action={<button className="primary" onClick={() => setEdit({})}>Add a place</button>}/>
        <div className="travel-filter"><label>Category <select aria-label="Filter places by category" value={filter}
          onChange={event => setFilter(event.target.value as Category | "")}>
          <option value="">All categories</option>{Object.entries(categories).map(([key,label]) => <option key={key} value={key}>{label}</option>)}
        </select></label></div>
        {!places.length && <Empty>{filter ? "No saved places in this category." : "Add a place or review suggestions from your saved sources."}</Empty>}
        {places.map(place => <article className="panel travel-place" key={place.id}>
          <div className="head"><div><small>{categories[place.category]} · {place.visited ? "Visited" : "Not visited"}
            {place.rating && ` · ${place.rating}/5`}</small><h3>{place.name}</h3></div>
            <div className="actions"><button onClick={() => setEdit({place})} aria-label={`Edit ${place.name}`}>Edit</button>
              <button onClick={() => setRemove(place)} aria-label={`Remove ${place.name}`}>Remove</button></div></div>
          {place.notes && <p>{place.notes}</p>}
          <p className="travel-map-reference">{place.coordinate_source ?
            <a href={place.map_reference} target="_blank" rel="noreferrer">{place.coordinate_source === "osm_node" ? "Verified OpenStreetMap node" : "User-confirmed map marker"}</a> :
            <small>No map reference yet</small>}</p>
          <Source evidence={place} open={open}/>
        </article>)}
      </section>
      <section className="stack">
        <Heading text="Suggestions" action={<button disabled={busy} onClick={() => void run(async () => {
          const result = await api<{added:number}>(path+"/suggestions","POST")
          await refresh();setMessage(result.added ? `Found ${result.added} new suggestions.` : "No new suggestions found.")
        })}>Scan saved sources</button>}/>
        {!data.suggestions.length && <Empty>Scan articles, links and notes in this book for place names.</Empty>}
        {data.suggestions.map(suggestion => <article key={suggestion.id} className="panel travel-suggestion">
          <small>{categories[suggestion.category]}</small><h3>{suggestion.name}</h3>
          <Source evidence={suggestion} open={open}/>
          <div className="actions"><button onClick={() => setEdit({suggestion})} aria-label={`Review ${suggestion.name}`}>Review</button>
            <button disabled={busy} aria-label={`Reject ${suggestion.name}`} onClick={() => void run(async () => {
              await api(path+`/suggestions/${suggestion.id}/reject`,"POST");await refresh()
            })}>Reject</button></div>
        </article>)}
      </section>
    </div>}
    {data && view === "Map" && <TravelMap places={data.places}/>}
    {data && view === "Itinerary" && <div className="stack"><Heading text="Day-by-day itinerary" action={<button disabled={busy} onClick={() => void run(refresh)}>Refresh</button>}/>
      <Itinerary days={data.days} places={data.places} save={savePlan} busy={busy}/></div>}
    {edit && <PlaceEditor edit={edit} close={() => setEdit(null)} save={async form => {
      await api(path+"/places"+(edit.place ? "/"+edit.place.id : ""),edit.place ? "PUT" : "POST",{
        name:fields(form,"name"),category:fields(form,"category"),notes:fields(form,"notes"),
        map_reference:fields(form,"map_reference"),confirm_pin:form.has("confirm_pin"),visited:form.has("visited"),suggestion:edit.suggestion?.id,
        rating:Number(form.get("rating")) || null,
      })
      await refresh();setEdit(null);setMessage("Place saved.")
    }}/>}
    {remove && <Dialog title="Remove place?" close={() => setRemove(null)}>
      <Form text="Remove place" submit={async () => {
        await api(path+`/places/${remove.id}`,"DELETE");await refresh();setRemove(null);setMessage("Place removed.")
      }}><p>{remove.name} will also be removed from the itinerary.</p></Form>
    </Dialog>}
  </div>
}
