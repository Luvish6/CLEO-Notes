import { useEffect, useState } from "react"
import { createPortal } from "react-dom"

interface BookCard {
  id: number
  title: string
  color: "rose" | "blue" | "mint" | "sand"
  icon: string
  pinned: boolean
  total: number
  completed: number
}

interface ShelfState {
  host: HTMLElement
  books: BookCard[]
}

export function Bookshelf() {
  const [shelf, setShelf] = useState<ShelfState | null>(null)

  useEffect(() => {
    document.documentElement.dataset.reactShelf = "1"
    function update(event: Event) {
      setShelf((event as CustomEvent<ShelfState | null>).detail)
    }
    document.addEventListener("link-notes:bookshelf", update)
    return () => {
      document.removeEventListener("link-notes:bookshelf", update)
      delete document.documentElement.dataset.reactShelf
    }
  }, [])

  if (!shelf) return null
  return createPortal(
    <div className="books" data-ui="react-shelf">
      {shelf.books.map(book => (
        <button className={`book ${book.color}`} key={book.id} type="button" data-action="book" data-id={book.id}>
          <span className="book-cover" aria-hidden="true"><span className="book-icon">{book.icon}</span></span>
          <strong>{book.title}{book.pinned ? " ★" : ""}</strong>
          <small>{book.completed} of {book.total} completed</small>
          <progress aria-label="Book completion" max={book.total || 1} value={book.completed} />
        </button>
      ))}
    </div>,
    shelf.host,
  )
}
