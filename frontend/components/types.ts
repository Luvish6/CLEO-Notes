export type Color = "rose" | "blue" | "mint" | "sand"
export type Status = "unread" | "read" | "done"
export type Page = "home" | "books" | "book" | "travel" | "inbox" | "items" | "ask" | "tasks" | "review" | "settings"
export type CaptureKind = "link" | "note" | "photo" | "pdf"
export interface Book {
  id: number; title: string; description: string; icon: string; color: Color
  pinned: boolean; archived: boolean; travel_destination?: string
}
export interface Item {
  id: number; book: number | null; title: string; content: string; summary: string
  platform: string; kind: CaptureKind; provenance: string; state: Status
  favorite: boolean; tags: string; created: number; review_at: number; review_step: number
  url: string | null; source_url: string | null; thumbnail_mime: string | null
  metadata_description: string; ocr_text?: string; mime: string | null; job: string
}
export interface Task { id: number; title: string; due: string; done: boolean; priority?: "low" | "normal" | "high" }
export interface Library {
  user: { id: number; name: string; email: string }
  books: Book[]; items: Item[]; tasks: Task[]
  review_days?: [number,number,number]
}
export interface Citation {id: number; title: string; excerpt: string; provenance: string; page?: number}
export interface Answer {mode: string; answer: string; message: string; citations: Citation[]}
export interface Reference {id: number; title: string}
export interface Insights {
  mode: string; source: {type: string; url?: string}; summary: string; detailed: string
  takeaways: string[]; tags: string[]; books: Reference[]; duplicates: Reference[]; related: Reference[]
  suggestions: {title: string; due: string | null}[]
}
export interface Brief {total: number; unread: number; completed: number; themes: string[]; recent: Reference[]}
export type Destination = {page: Page; id?: number}
export type Popup =
  | {type: "onboarding"}
  | {type: "capture"; kind: CaptureKind}
  | {type: "book"; id?: number}
  | {type: "item"; id: number; citation?: Citation; organize?: boolean}
  | {type: "import" | "brief" | "insights" | "study"; id: number}
  | {type: "task"; id?: number; suggestion?: {title: string; due: string | null}}
  | {type: "delete"; resource: "books" | "items" | "tasks" | "account"; id?: number}

export const provenance: Record<string,string> = {
  article:"Article text", metadata:"Page metadata only", caption:"Manual caption or description",
  transcript:"User-provided transcript", "authorized transcript":"Authorized YouTube transcript",
  "authorized post":"Authorized LinkedIn post", "authorized caption":"Authorized Instagram caption",
  note:"Personal note", "pdf text":"PDF text", "pdf without text":"PDF without extractable text", "screenshot OCR":"Screenshot OCR",
  "screenshot OCR and caption":"Screenshot OCR and manual caption", "url only":"URL only",
}
