import { useId } from "react"
import type { Book, Item } from "./types"

export const icons = {pages:"▤", travel:"✈", ideas:"✦", nature:"❋", recipes:"☷", study:"⌘", favorites:"★"}
const colorIcons = {rose:"▤",blue:"✈",mint:"❋",sand:"☷"}

export function Bookshelf({books, items, open}: {books: Book[]; items: Item[]; open: (id: number) => void}) {
  const progress = new Map<number, {total:number; done:number}>()
  for (const item of items) {
    if (item.book === null) continue
    const count = progress.get(item.book) ?? {total:0,done:0}
    count.total++
    if (item.state === "done") count.done++
    progress.set(item.book,count)
  }
  return <div className="editorial-shelf" data-ui="react-shelf">
    {books.map(book => <ShelfBook key={book.id} book={book} progress={progress.get(book.id)} open={open}/>)}
  </div>
}

function ShelfBook({book, progress, open}: {
  book: Book; progress?: {total:number; done:number}; open: (id: number) => void
}) {
  const titleId = useId()
  const detailsId = useId()
  const {total,done} = progress ?? {total:0,done:0}
  const icon = icons[book.icon as keyof typeof icons] || colorIcons[book.color]
  return <article className={`shelf-book shelf-${book.color}`}>
    <button type="button" className="shelf-open" aria-labelledby={titleId}
      aria-describedby={detailsId} onClick={() => open(book.id)}>
      <span className="shelf-pages" aria-hidden="true"/>
      <span className="shelf-jacket">
        <span className="shelf-art" aria-hidden="true"/>
        <span className="shelf-glyph" aria-hidden="true">{icon}</span>
        {Boolean(book.pinned) && <span className="shelf-pin" aria-hidden="true">★</span>}
        <span className="shelf-title" id={titleId}>{book.title}</span>
      </span>
    </button>
    <span className="shelf-caption" id={detailsId}>
      {Boolean(book.pinned) && <span className="visually-hidden">Pinned. </span>}
      {book.travel_destination && <span className="shelf-destination">{book.travel_destination}</span>}
      <span>{total ? `${done} of ${total} completed` : "No saved items"}</span>
    </span>
    {total > 0 && <progress aria-hidden="true" max={total} value={done}/>}
  </article>
}
