import type { Book, Item } from "./types"

export const icons = {pages:"▤", travel:"✈", ideas:"✦", nature:"❋", recipes:"☷", study:"⌘", favorites:"★"}
const colorIcons = {rose:"▤",blue:"✈",mint:"❋",sand:"☷"}

export function Bookshelf({books, items, open}: {books: Book[]; items: Item[]; open: (id: number) => void}) {
  return <div className="books" data-ui="react-shelf">
    {books.map(book => {
      const saved = items.filter(item => item.book === book.id)
      const done = saved.filter(item => item.state === "done").length
      return <button className={`book ${book.color}`} key={book.id} onClick={() => open(book.id)}>
        <span className={`book-cover${book.travel_destination ? " travel-shelf-cover" : ""}`} aria-hidden="true">
          <span className="book-icon">{icons[book.icon as keyof typeof icons] || colorIcons[book.color]}</span>
        </span>
        <strong>{book.title}{book.pinned ? " ★" : ""}</strong>
        {book.travel_destination && <small className="travel-shelf-destination">{book.travel_destination}</small>}
        <small>{done} of {saved.length} completed</small>
        <progress aria-label="Book completion" max={saved.length || 1} value={done} />
      </button>
    })}
  </div>
}
