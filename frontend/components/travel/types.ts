export const categories = {
  attractions:"Attractions", restaurants:"Restaurants", hotels:"Hotels", activities:"Activities", transport:"Transport",
} as const
export type Category = keyof typeof categories
export interface Evidence {
  item: number | null
  source_title: string | null
  source_url: string | null
  excerpt: string | null
}
export interface Suggestion extends Evidence { id: number; name: string; category: Category }
export interface Place extends Suggestion {
  notes: string
  visited: boolean
  rating: number | null
  latitude: number | null
  longitude: number | null
  coordinate_source: "" | "osm_node" | "confirmed_pin"
  map_reference: string
}
export interface Day { day: number; places: number[] }
export interface TravelData { places: Place[]; suggestions: Suggestion[]; days: Day[]; revision: string }
