import { useState } from "react"
import { Empty, Form } from "../primitives"
import type { Day, Place } from "./types"
import { categories } from "./types"

export function Itinerary({days,places,save,busy}: {
  days: Day[]; places: Place[]; save: (days: Day[]) => Promise<void>; busy: boolean
}) {
  const [day,setDay] = useState(1)
  const [failure,setFailure] = useState("")
  const dayStops = days.find(entry => entry.day === day)?.places ?? []
  function update(number: number, ids: number[]) {
    return [...days.filter(entry => entry.day !== number),...(ids.length ? [{day:number,places:ids}] : [])]
      .sort((a,b) => a.day-b.day)
  }
  async function change(number: number, ids: number[]) {
    setFailure("")
    try {await save(update(number,ids))}
    catch (error) {setFailure(error instanceof Error ? error.message : "The itinerary could not be saved.")}
  }
  async function move(from: Day, place: number) {
    setFailure("")
    const stops = from.places.filter(id => id !== place)
    const next = update(day,[...dayStops,place])
      .map(entry => entry.day === from.day ? {...entry,places:stops} : entry)
      .filter(entry => entry.places.length)
    try {await save(next)}
    catch (error) {setFailure(error instanceof Error ? error.message : "The stop could not be moved.")}
  }
  return <div className="stack">
    <div className="panel travel-day-builder"><Form text="Add stop" submit={async data => {
      const place = Number(data.get("place"))
      if (place && !dayStops.includes(place)) await save(update(day,[...dayStops,place]))
    }}>
      <label>Day<select aria-label="Itinerary day" value={day} onChange={event => setDay(Number(event.target.value))}>
        {Array.from({length:60},(_,index) => <option key={index+1} value={index+1}>Day {index+1}</option>)}
      </select></label>
      <label>Place<select name="place" aria-label="Itinerary place" required>
        <option value="">Choose a saved place</option>
        {places.filter(place => !dayStops.includes(place.id)).map(place => <option key={place.id} value={place.id}>{place.name}</option>)}
      </select></label>
    </Form></div>
    {failure && <p className="form-error" role="alert">{failure}</p>}
    {!days.length && <Empty>Add a saved place to start planning your first day.</Empty>}
    {days.map(entry => <section key={entry.day} className="travel-day" aria-label={`Day ${entry.day} itinerary`}>
      <div className="travel-day-label"><h3>Day <span>{entry.day}</span></h3>
        <small>{entry.places.length} {entry.places.length === 1 ? "stop" : "stops"}</small></div>
      <ol>{entry.places.map((id,index) => {
        const place = places.find(place => place.id === id)
        if (!place) return null
        function reorder(offset: number) {
          const order = [...entry.places]
          const swap = order[index+offset]
          order[index+offset] = order[index]
          order[index] = swap
          void change(entry.day,order)
        }
        return <li key={id}><div><strong>{place.name}</strong><small>{categories[place.category]}{place.visited ? " · Visited" : ""}</small></div>
          <div className="actions">
            <button disabled={busy || index === 0} aria-label={`Move ${place.name} up`} onClick={() => reorder(-1)}>↑</button>
            <button disabled={busy || index === entry.places.length-1} aria-label={`Move ${place.name} down`} onClick={() => reorder(1)}>↓</button>
            {day !== entry.day && !dayStops.includes(id) && <button disabled={busy} aria-label={`Move ${place.name} to day ${day}`}
              onClick={() => void move(entry,id)}>Move to Day {day}</button>}
            <button disabled={busy} aria-label={`Remove ${place.name} from day ${entry.day}`}
              onClick={() => void change(entry.day,entry.places.filter(stop => stop !== id))}>Remove</button>
          </div>
        </li>
      })}</ol>
    </section>)}
  </div>
}
