export const icons = {
  pages:'▤', travel:'✈', ideas:'✦', nature:'❋', recipes:'☷', study:'⌘', favorites:'★'
}

export function bookIcon(book) {
  return icons[book.icon] || {rose:'▤',blue:'✈',mint:'❋',sand:'☷'}[book.color] || icons.pages
}

export function loadingLibrary() {
  return '<main class="boot" aria-busy="true"><p role="status">Opening your library…</p><span></span><span></span><span></span></main>'
}

export function processingLabel(job) {
  return {queued:'Metadata queued',failed:'Metadata unavailable'}[job] || ''
}
