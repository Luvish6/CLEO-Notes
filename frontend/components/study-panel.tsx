import { useEffect, useState } from "react"
import { api } from "./client"
import { Empty } from "./primitives"
import type { Citation } from "./types"

interface Progress {attempts: number; correct: number; reviews: number}
interface Card {id: string; prompt: string; options: string[]; progress: Progress}
interface Grade {answer: string; correct: boolean | null; citation: Citation; progress: Progress}
type Mode = "quiz" | "flashcard"

export function StudyPanel({book, openSource}: {book: number; openSource: (citation: Citation) => void}) {
  const [cards,setCards] = useState<Card[] | null>(null)
  const [mode,setMode] = useState<Mode>("quiz")
  const [index,setIndex] = useState(0)
  const [grade,setGrade] = useState<Grade | null>(null)
  const [pending,setPending] = useState(false)
  const [error,setError] = useState("")
  useEffect(() => {
    let live = true
    api<{cards: Card[]}>(`books/${book}/study`).then(
      result => {
        if (!live) return
        setCards(result.cards)
        if (!result.cards.some(card => card.options.length)) setMode("flashcard")
      },
      failure => {if (live) setError(failure.message)},
    )
    return () => {live = false}
  }, [book])

  const choices = cards?.filter(card => mode === "flashcard" || card.options.length)
  const card = choices?.[index]
  const totals = (cards || []).reduce((sum, entry) => ({
    attempts:sum.attempts+entry.progress.attempts,
    correct:sum.correct+entry.progress.correct,
    reviews:sum.reviews+entry.progress.reviews,
  }), {attempts:0,correct:0,reviews:0})
  function select(nextMode: Mode) {
    setMode(nextMode);setIndex(0);setGrade(null);setError("")
  }
  async function answer(value = "") {
    if (!card || pending || grade) return
    setPending(true);setError("")
    try {
      const result = await api<Grade>(`books/${book}/study`,"POST",{question:card.id,mode,answer:value})
      setGrade(result)
      setCards(current => current?.map(entry => entry.id === card.id ? {...entry,progress:result.progress} : entry) ?? null)
    } catch (issue) {setError(issue instanceof Error ? issue.message : "Unable to record this answer.")}
    finally {setPending(false)}
  }
  if (!cards) return error ? <p role="alert" className="form-error">{error}</p> : <p role="status">Preparing study cards…</p>
  if (!cards.length) return <Empty>Save a note, article, transcript, or PDF with enough text to create study cards.</Empty>
  return <div className="stack">
    <p className="muted">Extractive practice from your saved sources</p>
    <div className="actions">
      <button disabled={pending || !cards.some(card => card.options.length)} aria-pressed={mode === "quiz"} onClick={() => select("quiz")}>Quiz</button>
      <button disabled={pending} aria-pressed={mode === "flashcard"} onClick={() => select("flashcard")}>Flashcards</button>
    </div>
    <small>{totals.correct} of {totals.attempts} quiz answers correct · {totals.reviews} flashcard reviews</small>
    {card && <div className="panel stack">
      <small>Card {index+1} of {choices?.length}</small>
      <p className="prose">{card.prompt}</p>
      {!grade && (mode === "quiz" ? <div className="actions">{card.options.map(option =>
        <button key={option} disabled={pending} onClick={() => void answer(option)}>{option}</button>)}</div> :
        <div><button className="primary" disabled={pending} onClick={() => void answer()}>Reveal answer</button></div>)}
      {grade && <div className="stack" aria-live="polite">
        <strong>{grade.correct === null ? "Answer" : grade.correct ? "Correct" : "Correct answer"}: {grade.answer}</strong>
        <p className="prose">{grade.citation.excerpt}</p>
        <div className="actions">
          <button onClick={() => openSource(grade.citation)}>{grade.citation.title}{grade.citation.page ? ` · Page ${grade.citation.page}` : ""}</button>
          <button className="primary" onClick={() => {setGrade(null);setIndex((index+1) % (choices?.length || 1))}}>Next card</button>
        </div>
      </div>}
    </div>}
    {error && <p role="alert" className="form-error">{error}</p>}
  </div>
}
