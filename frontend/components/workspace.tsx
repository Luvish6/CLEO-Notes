import { useEffect, useMemo, useRef, useState } from "react"
import { ApiError, api } from "./client"
import { AuthScreen, Settings } from "./account"
import type { Capabilities } from "./account"
import { Brand, Empty, Heading } from "./primitives"
import { Skeleton } from "./ui/skeleton"
import { Bookshelf } from "./bookshelf"
import { DailyWorkspace, Dashboard, TaskWorkspace } from "./views"
import { Ask, Browse } from "./knowledge"
import type { ReviewAction } from "./views"
import { WorkspaceDialog } from "./workspace-dialogs"
import type { Destination, Library, Page, Popup, Task } from "./types"
import { TravelBook } from "./travel/travel-book"

const navigation: [Page,string,string][] = [
  ["home","⌂","Home"],["books","▤","My Books"],["inbox","↓","Smart Inbox"],["items","▧","All Saved Items"],
  ["ask","✦","Ask Your Book"],["tasks","✓","Tasks"],["review","◷","Daily Review"],
]

export function Workspace() {
  const [library,setLibrary] = useState<Library | null>(null)
  const [loading,setLoading] = useState(true)
  const [loadIssue,setLoadIssue] = useState("")
  const [firstSourceGuide,setFirstSourceGuide] = useState(false)
  const [destination,setDestination] = useState<Destination>({page:"home"})
  const [popup,setPopup] = useState<Popup | null>(null)
  const [mobile,setMobile] = useState(false)
  const [focusSearch,setFocusSearch] = useState(false)
  const [notice,setNotice] = useState("")
  const [dark,setDark] = useState(false)
  const [capabilities,setCapabilities] = useState<Capabilities | null>(null)
  const noticeTimer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const refreshVersion = useRef(0)
  const main = useRef<HTMLElement>(null)
  const menuButton = useRef<HTMLButtonElement>(null)
  const navigationPanel = useRef<HTMLElement>(null)
  const browseItems = useMemo(() => {
    const items = library?.items ?? []
    return destination.page === "book" ? items.filter(item => item.book === destination.id) :
      destination.page === "inbox" ? items.filter(item => item.book === null) : items
  }, [library,destination.page,destination.id])

  function announce(message: string) {
    if (noticeTimer.current) clearTimeout(noticeTimer.current)
    setNotice(message)
    if (message) noticeTimer.current = setTimeout(() => setNotice(""),4500)
  }

  useEffect(() => {
    let mounted = true
    setDark(localStorage.getItem("ln-theme") === "dark")
    api<Library>("library").then(data => {if (mounted) setLibrary(data)}, error => {
      if (mounted && !(error instanceof ApiError && error.status === 401)) setLoadIssue(error.message)
    }).finally(() => {if (mounted) setLoading(false)})
    api<Capabilities>("capabilities").then(features => {if (mounted) setCapabilities(features)}, () => {})
    return () => {
      mounted = false
      if (noticeTimer.current) clearTimeout(noticeTimer.current)
    }
  }, [])

  useEffect(() => {
    document.documentElement.classList.toggle("dark",dark)
  }, [dark])

  useEffect(() => {
    if (mobile) navigationPanel.current?.querySelector<HTMLElement>(".drawer-close")?.focus()
  }, [mobile])

  useEffect(() => {
    const desktop = window.matchMedia("(min-width: 851px)")
    function sync(event: MediaQueryListEvent) {
      if (event.matches) setMobile(false)
    }
    desktop.addEventListener("change",sync)
    return () => desktop.removeEventListener("change",sync)
  }, [])

  const signedIn = !!library
  useEffect(() => {
    function keyboard(event: KeyboardEvent) {
      const target = event.target
      if (!signedIn || popup || event.isComposing) return
      if (event.key === "Escape" && mobile) {
        event.preventDefault()
        setMobile(false)
        menuButton.current?.focus()
        return
      }
      if (event.key === "Tab" && mobile) {
        const choices = navigationPanel.current?.querySelectorAll<HTMLElement>("button:not([disabled]),a[href]")
        if (!choices?.length) return
        const first = choices[0], last = choices[choices.length-1]
        if (!navigationPanel.current?.contains(document.activeElement) ||
          (event.shiftKey ? document.activeElement === first : document.activeElement === last)) {
          event.preventDefault()
          const next = event.shiftKey ? last : first
          next.focus()
        }
        return
      }
      if (target instanceof HTMLElement && target.closest("input,textarea,select,[contenteditable]")) return
      if (event.key === "/" || ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k")) {
        event.preventDefault();setMobile(false);setFocusSearch(true);setDestination({page:"items"})
      } else if (event.key.toLowerCase() === "n" && !event.metaKey && !event.ctrlKey && !event.altKey) {
        event.preventDefault();setPopup({type:"capture",kind:"link"})
      }
    }
    document.addEventListener("keydown",keyboard)
    return () => document.removeEventListener("keydown",keyboard)
  }, [popup,signedIn,mobile])

  async function changed(message = "") {
    const version = ++refreshVersion.current
    const updated = await api<Library>("library")
    if (version === refreshVersion.current) {
      setLibrary(updated)
      if (updated.items.length) setFirstSourceGuide(false)
      if (message) announce(message)
    }
    return updated
  }

  function go(to: Destination) {
    setMobile(false);setFocusSearch(false);setDestination(to)
    window.scrollTo(0,0)
    requestAnimationFrame(() => main.current?.focus({preventScroll:true}))
  }
  function closeNavigation() {setMobile(false);menuButton.current?.focus()}
  function search() {go({page:"items"});setFocusSearch(true);requestAnimationFrame(() => document.querySelector<HTMLInputElement>('input[aria-label="Search saved items"]')?.focus())}
  function signOut() {refreshVersion.current++;setLibrary(null);setPopup(null);setDestination({page:"home"});setFirstSourceGuide(false);announce("")}
  async function guarded(action: () => Promise<void>) {
    try {await action()} catch (issue) {announce(issue instanceof Error ? issue.message : "The request failed.")}
  }
  function toggle(task: Task,done: boolean) {return guarded(async () => {
    await api(`tasks/${task.id}`,"PUT",{title:task.title,due:task.due || null,done});await changed()
  })}
  function review(id: number,action: ReviewAction) {return guarded(async () => {
    await api(`items/${id}/review/${action}`,"POST");await changed("Review updated.")
  })}
  async function quickSave(url: string) {
    const result = await api<{id:number; duplicate:boolean}>("items","POST",{kind:"link",url})
    await changed(result.duplicate ? "Already in your library." : "Saved to Smart Inbox.")
    if (result.duplicate) setPopup({type:"item",id:result.id})
  }

  if (loading) return <main className="boot account-loading" id="main" aria-busy="true">
    <p role="status">Opening your library…</p><Skeleton className="h-24"/><Skeleton className="h-12 w-4/5"/><Skeleton className="h-12 w-3/5"/>
  </main>
  if (!library) return <AuthScreen loadIssue={loadIssue} emailAuth={capabilities?.email_auth} enter={async registered => {
    await changed();setLoadIssue("");go({page:"home"})
    if (registered) setPopup({type:"onboarding"})
  }}/>

  const {page,id} = destination
  const accountInitials = library.user.name.slice(0,2).toUpperCase()
  const book = library.books.find(book => book.id === id)
  const activeBooks = library.books.filter(book => !book.archived)
  const archivedBooks = library.books.filter(book => book.archived)
  const sectionTitle = page === "book" || page === "travel" ? book?.title : page === "settings" ? "Settings" : navigation.find(entry => entry[0] === page)?.[2]
  const openBook = (id: number) => go({page:library.books.find(entry => entry.id === id)?.travel_destination ? "travel" : "book",id})
  const popupKey = popup ? [popup.type,"id" in popup ? popup.id : "",popup.type === "capture" ? popup.kind : ""].join("/") : ""
  return <div className="layout cleo-workspace">
    {mobile && <div className="drawer-shade" aria-hidden="true" onClick={closeNavigation}/>}
    <aside id="workspace-nav" ref={navigationPanel} className={mobile ? "open" : ""}>
      <div className="nav-brand"><Brand/>
        <button type="button" className="mobile drawer-close" aria-label="Close navigation" onClick={closeNavigation}>×</button>
      </div>
      <nav className="nav" aria-label="Workspace">{navigation.map(([key,icon,title]) =>
        <button key={key} aria-current={page === key ? "page" : undefined} onClick={() => go({page:key})}>
          <span className="icon" aria-hidden="true">{icon}</span>{title}</button>)}
        <a className="offline-nav" href="/capture/"><span className="icon" aria-hidden="true">◔</span>Offline capture</a>
      </nav>
      <nav className="nav cleo-side-books" aria-label="Your books"><p>Your books</p>
        {activeBooks.slice(0,7).map(entry => <button key={entry.id}
          aria-current={(page === "book" || page === "travel") && id === entry.id ? "page" : undefined}
          onClick={() => openBook(entry.id)}><span className={`nav-book-mark ${entry.color}`} aria-hidden="true"/><span>{entry.title}</span></button>)}
        <button className="nav-add-book" onClick={() => {setMobile(false);setPopup({type:"book"})}}>+ New book</button>
      </nav>
      <div className="nav aside-foot"><button aria-current={page === "settings" ? "page" : undefined}
        onClick={() => go({page:"settings"})}><span className="icon" aria-hidden="true">⚙</span>Settings</button></div>
    </aside>
    <div className="workspace-body"><header className="workspace-bar">
      <button ref={menuButton} className="mobile" aria-label="Toggle navigation" aria-expanded={mobile} aria-controls="workspace-nav"
        onClick={() => setMobile(!mobile)}><span aria-hidden="true">☰</span></button>
      <strong className="crumb">{sectionTitle}</strong>
      <div className="actions workspace-actions" inert={mobile || undefined}><button type="button" onClick={search}><span aria-hidden="true">⌕</span> Search</button>
        <button className="primary" onClick={() => setPopup({type:"capture",kind:"link"})}>+ Save</button>
        <button className="account-mark" aria-label={`${accountInitials}, Account settings`} onClick={() => go({page:"settings"})}>{accountInitials}</button></div>
    </header>
    <main className="content" id="main" tabIndex={-1} ref={main} inert={mobile || undefined}>
      {firstSourceGuide && activeBooks.length > 0 && (page === "home" || page === "book" || page === "travel" || page === "books") &&
        <section className="panel first-source" aria-label="Get started">
          <div><h2>Save your first source</h2><p className="muted">Add a link or note to begin building your library.</p></div>
          <div className="actions"><button className="primary" onClick={() => setPopup({type:"capture",kind:"link"})}>Save a source</button>
            <button onClick={() => setFirstSourceGuide(false)}>Dismiss</button></div>
        </section>}
      {page === "home" && <Dashboard library={library} go={go} open={setPopup} save={quickSave} toggle={toggle}/>}
      {page === "books" && <><Heading text="My Books" main action={<button className="primary" onClick={() => setPopup({type:"book"})}>+ New book</button>}/>
        {activeBooks.length ? <Bookshelf books={activeBooks} items={library.items} open={openBook}/> : <Empty>Create your first book to organize saved sources.</Empty>}
        {!!archivedBooks.length && <><h2 className="cleo-spaced">Archived</h2><Bookshelf books={archivedBooks} items={library.items} open={openBook}/></>}</>}
      {(page === "book" || page === "inbox" || page === "items") && <div key={page+"/"+(id||0)} className={page === "book" ? "book-opening" : undefined}>
        <Browse items={browseItems} inbox={page === "inbox"} book={page === "book" ? book : undefined}
          title={sectionTitle || "Book unavailable"} go={go} open={setPopup} focusSearch={focusSearch}
          update={async (id, update) => {
            await api(`items/${id}`,"PATCH",update)
            await changed("Item updated.")
          }}/>
      </div>}
      {page === "travel" && <div key={id} className="book-opening">{book?.travel_destination ? <TravelBook book={book} go={go} open={setPopup}/> :
        <Empty>This Travel Book is unavailable.</Empty>}</div>}
      {page === "ask" && <Ask key={id || 0} books={library.books} scope={id} open={setPopup}/>}
      {page === "tasks" && <TaskWorkspace rows={library.tasks} open={setPopup} toggle={toggle}/>}
      {page === "review" && <DailyWorkspace library={library} open={setPopup} review={review} toggle={toggle}/>}
      {page === "settings" && <Settings library={library} capabilities={capabilities} dark={dark}
        theme={() => {localStorage.setItem("ln-theme",dark ? "light" : "dark");setDark(!dark)}}
        saveSchedule={async days => {
          await api("settings/review","PUT",{days})
          await changed("Review schedule saved.")
        }}
        signOut={() => guarded(async () => {await api("logout","POST");signOut()})}
        deleteAccount={() => setPopup({type:"delete",resource:"account"})}
        guide={() => setPopup({type:"onboarding"})}/>}
    </main></div>
    {popup && <WorkspaceDialog key={popupKey} popup={popup} library={library} destination={destination}
      close={() => setPopup(null)} open={setPopup} changed={changed} go={go} signOut={signOut} pdfEnabled={!!capabilities?.pdf} guideFirstSource={() => setFirstSourceGuide(true)}/>}
    <div id="toast" role="status">{notice}</div>
  </div>
}
