import { useEffect, useState } from "react"
import { api } from "./client"
import { Empty } from "./primitives"
import type { Citation } from "./types"

interface Progress {attempts: number; correct: number; reviews: number}
interface Card {id: string; prompt: string; options: string[]; progress: Progress}
type StudyCitation = Omit<Citation,"provenance">
interface Grade {answer: string; correct: boolean | null; citation: StudyCitation; progress: Progress}
type Mode = "quiz" | "flashcard"

export function StudyPanel({book, reviewDays, openSource}: {
  book: number; reviewDays: number[]; openSource: (citation: StudyCitation) => void
}) {
  const [cards,setCards] = useState<Card[] | null>(null)
  const [mode,setMode] = useState<Mode>("quiz")
  const [index,setIndex] = useState(0)
  const [grade,setGrade] = useState<Grade | null>(null)
  const [pending,setPending] = useState(false)
  const [error,setError] = useState("")
  const [round,setRound] = useState({answered:0,correct:0})
  const [finished,setFinished] = useState(false)
  const [selected,setSelected] = useState("")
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
    setMode(nextMode);setIndex(0);setGrade(null);setError("");setSelected("")
    setRound({answered:0,correct:0});setFinished(false)
  }
  async function answer(value = "") {
    if (!card || pending || grade) return
    setPending(true);setError("");setSelected(value)
    try {
      const result = await api<Grade>(`books/${book}/study`,"POST",{question:card.id,mode,answer:value})
      setGrade(result)
      setRound(previous => ({answered:previous.answered+1,correct:previous.correct+Number(result.correct === true)}))
      setCards(current => current?.map(entry => entry.id === card.id ? {...entry,progress:result.progress} : entry) ?? null)
    } catch (issue) {setError(issue instanceof Error ? issue.message : "Unable to record this answer.")}
    finally {setPending(false)}
  }
  if (!cards) return error ? <p role="alert" className="form-error">{error}</p> : <p role="status">Preparing study cards…</p>
  if (!cards.length) return <Empty>Save a note, article, transcript, or PDF with enough text to create study cards.</Empty>
  const length = choices?.length ?? 0
  const feedback = grade && <div className="study-feedback" aria-live="polite">
    <strong>{grade.correct === null ? "Answer" : grade.correct ? "Correct" : "Correct answer"} · {grade.answer}</strong>
    <blockquote>{grade.citation.excerpt}</blockquote>
    <button onClick={() => openSource(grade.citation)}>{grade.citation.title}{grade.citation.page ? ` · Page ${grade.citation.page}` : ""}</button>
  </div>
  return <div className="study-workspace">
    <div className="actions study-modes" aria-label="Practice mode">
      <button disabled={pending || !cards.some(card => card.options.length)} aria-pressed={mode === "quiz"} onClick={() => select("quiz")}>Quiz</button>
      <button disabled={pending} aria-pressed={mode === "flashcard"} onClick={() => select("flashcard")}>Flashcards</button>
    </div>
    <div className="study-progress">
      <span>{round.answered} of {length} answered this round</span>
      <progress aria-label="Practice round progress" value={round.answered} max={length || 1}/>
    </div>
    {finished ? <section className="study-face">
      <h3>Round complete</h3>
      <p role="status">{mode === "quiz" ? `${round.correct} of ${round.answered} answers correct` : `${round.answered} flashcards reviewed`}</p>
      <button className="primary" onClick={() => select(mode)}>Practice again</button>
    </section> : card && <>
      {mode === "flashcard" ? <div className="study-flip">
        <div className={`study-card ${grade ? "flipped" : ""}`}>
          <div className="study-face" aria-hidden={!!grade}>
            <small>Flashcard {index+1} of {length}</small>
            <p className="study-prompt">{card.prompt}</p>
          </div>
          {grade && <div className="study-face study-back">{feedback}</div>}
        </div>
      </div> : <section className="study-face">
        <small>Question {index+1} of {length}</small>
        <p className="study-prompt">{card.prompt}</p>
        <div className="study-options">{card.options.map(option =>
          <button key={option} disabled={pending || !!grade}
            className={grade ? option === grade.answer ? "study-correct" : option === selected ? "study-incorrect" : undefined : undefined}
            onClick={() => void answer(option)}>{option}</button>)}</div>
        {feedback}
      </section>}
      <div className="actions">
        {grade ? <button className="primary" onClick={() => {
          setGrade(null);setSelected("")
          if (index+1 === length) setFinished(true)
          else setIndex(index+1)
        }}>{index+1 === length ? "See results" : "Next card"}</button> :
          mode === "flashcard" && <button className="primary" disabled={pending} onClick={() => void answer()}>Reveal answer</button>}
        {pending && <small role="status">Checking your saved source…</small>}
      </div>
    </>}
    {error && <p role="alert" className="form-error">{error}</p>}
    <details className="practice-history">
      <summary>Study history and review schedule</summary>
      <p>{totals.correct} of {totals.attempts} quiz answers correct · {totals.reviews} flashcard {totals.reviews === 1 ? "review" : "reviews"}</p>
      <p>Saved-source review intervals: {reviewDays.join(", ")} days. View due sources in Daily Review.</p>
    </details>
  </div>
}
