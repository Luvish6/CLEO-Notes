import { useEffect, useRef, useState } from "react"
import type { Map as LeafletMap, Marker } from "leaflet"
import { Empty } from "../primitives"
import type { Place } from "./types"

export function TravelMap({places}: {places: Place[]}) {
  const host = useRef<HTMLDivElement>(null)
  const controller = useRef<{map: LeafletMap; markers: Map<number, Marker>} | null>(null)
  const [state,setState] = useState<"loading" | "ready" | "tile-error" | "failed">("loading")
  const mapped = places.filter(place => place.latitude !== null && place.longitude !== null)

  useEffect(() => {
    const node = host.current
    if (!node) return
    let active = true
    let map: LeafletMap | undefined
    let resize: ResizeObserver | undefined
    setState("loading")
    void import("leaflet").then(L => {
      if (!active) return
      const visible = places.filter(place => place.latitude !== null && place.longitude !== null)
      map = L.map(node,{scrollWheelZoom:false,maxZoom:19})
      const markers = new Map<number,Marker>()
      controller.current = {map,markers}
      const tiles = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png",{
        attribution:'&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
        maxZoom:19,
      })
      tiles.on("tileerror", () => {if (active) setState("tile-error")})
      tiles.addTo(map)
      const points = visible.map(place => {
        const point = L.latLng(place.latitude!,place.longitude!)
        const marker = L.marker(point,{title:place.name,alt:place.name,keyboard:true,
          icon:L.divIcon({className:`travel-marker travel-marker-${place.category}`,iconSize:[20,20],iconAnchor:[10,10]})})
        const popup = document.createElement("strong")
        popup.textContent = place.name
        marker.bindPopup(popup).addTo(map!)
        markers.set(place.id,marker)
        return point
      })
      map.fitBounds(L.latLngBounds(points),{padding:[32,32],maxZoom:15,animate:false})
      resize = new ResizeObserver(() => map?.invalidateSize({pan:false}))
      resize.observe(node)
      setState(current => current === "tile-error" ? current : "ready")
    }).catch(() => {if (active) setState("failed")})
    return () => {
      active = false
      resize?.disconnect()
      map?.remove()
      controller.current = null
    }
  }, [places])

  if (!mapped.length) return <Empty>Add an OpenStreetMap reference to a saved place to show it here.</Empty>
  return <div className="stack">
    <div className="travel-map-caption"><h2>Saved places map</h2>
      <p className="muted">{mapped.length} of {places.length} saved places have map references.</p></div>
    <div ref={host} className="travel-map" role="region" aria-label="Interactive map of saved places"/>
    {state === "loading" && <p role="status">Loading the map…</p>}
    {state === "tile-error" && <p role="status">Some map tiles are unavailable. Your pins and source links are still accessible.</p>}
    {state === "failed" && <p role="status">The interactive map could not load. Open a saved reference below.</p>}
    <ul className="travel-map-list" aria-label="Mapped places">{mapped.map(place => <li key={place.id}>
      <button disabled={state === "loading" || state === "failed"} onClick={() => {
        const map = controller.current
        const marker = map?.markers.get(place.id)
        if (marker && map) {map.map.panTo(marker.getLatLng(),{animate:false});marker.openPopup()}
      }}>{place.name}</button>
      <small>{place.visited ? "Visited" : "Not visited"}</small>
      <a href={place.map_reference} target="_blank" rel="noreferrer">Open map reference</a>
    </li>)}</ul>
    <p className="muted"><a href="https://www.openstreetmap.org/fixthemap" target="_blank" rel="noreferrer">Report a map issue</a></p>
  </div>
}
