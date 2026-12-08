import {bookIcon, icons, loadingLibrary, processingLabel} from './ui.js'
const root=document.querySelector('#app'), modal=document.querySelector('#modal'), toast=document.querySelector('#toast')
let library, view='home', book, result, scope='', question='', filters={}, grid=false, timer
const nav={home:['⌂','Home'],books:['▤','My Books'],inbox:['↓','Smart Inbox'],items:['▧','All Saved Items'],ask:['✦','Ask AI'],tasks:['✓','Tasks'],review:['◷','Daily Review'],settings:['⚙','Settings']}
const colors=['rose','blue','mint','sand'], states=['unread','read','done']
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const btn=(label,action,id='',style='')=>`<button type="button" class="${style}" data-action="${action}" data-id="${esc(id)}">${esc(label)}</button>`
const opt=(name,choices,value,label=name)=>`<select name="${name}" aria-label="${label}">${choices.map(([id,text])=>`<option value="${esc(id)}" ${String(id)===String(value??'')?'selected':''}>${esc(text)}</option>`).join('')}</select>`
const label=(name,input)=>`<label>${name}${input}</label>`
const input=(name,value='',attrs='')=>`<input name="${name}" value="${esc(value)}" ${attrs}>`
const text=(name,value='',attrs='')=>`<textarea name="${name}" ${attrs}>${esc(value)}</textarea>`
const check=(name,value,title)=>`<span><input type="checkbox" name="${name}" ${value?'checked':''}> ${title}</span>`
const form=(kind,fields,title='Save',id='')=>`<form class="form" data-form="${kind}" data-id="${id}">${fields}<p class="form-error" role="alert"></p><div class="actions end"><button class="primary">${title}</button></div></form>`
const heading=(title,action='',large=false)=>`<div class="head"><${large?'h1':'h2'}>${esc(title)}</${large?'h1':'h2'}>${action}</div>`
const empty=msg=>`<div class="empty">${esc(msg)}</div>`
const get=(list,id)=>list.find(i=>i.id===Number(id))
const active=()=>library.books.filter(b=>!b.archived)
const bookChoices=()=>[['','Smart Inbox'],...library.books.map(b=>[b.id,b.title])]
const due=()=>library.items.filter(i=>i.state!=='done'&&(i.state==='unread'||i.favorite)&&i.review_step<3&&i.review_at<=Date.now()/1000)
const today=()=>new Date().toLocaleDateString(undefined,{weekday:'long',month:'long',day:'numeric'})
const brand='<div class="brand"><span class="mark" aria-hidden="true">▤</span> Link Notes</div>'
const theme=()=>document.documentElement.classList.toggle('dark',localStorage.getItem('ln-theme')==='dark')
theme()
async function api(path,method='GET',body){
 const r=await fetch('/api/'+path,{method,headers:body?{'Content-Type':'application/json'}:{},body:body?JSON.stringify(body):undefined})
 if(r.status===204)return
 const payload=await r.json().catch(()=>({}))
 if(!r.ok){const e=new Error(typeof payload.detail==='string'?payload.detail:'Check the fields and try again.');e.status=r.status;throw e}
 return payload
}
function say(message){toast.textContent=message;clearTimeout(timer);timer=setTimeout(()=>toast.textContent='',4200)}
async function refresh(){library=await api('library');render()}
function auth(create=false){
 root.innerHTML=`<main class="auth" id="main"><div class="auth-copy"><span class="eyebrow">Your personal knowledge hub</span><h1>Keep the good things you find.</h1><p>Bring links, notes and ideas together in a library you’ll actually come back to.</p></div><section>${brand}<h2>${create?'Create your account':'Sign in to your library'}</h2>${form(create?'register':'login',(create?label('Name',input('name','','autocomplete="name" maxlength="70"')):'')+label('Email',input('email','','type="email" autocomplete="email" required'))+label('Password',input('password','',`type="password" minlength="10" maxlength="128" autocomplete="${create?'new-password':'current-password'}" required`)),create?'Create account':'Sign in')}<div class="actions">${btn(create?'Sign in':'Create account',create?'signin':'signup')}${btn('Explore demo library','demo')}</div></section></main>`
}
function go(next,id){view=next;book=Number(id)||null;filters={};if(next==='ask'){scope=id||'';result=undefined;question=''}render();window.scrollTo(0,0);document.querySelector('main').focus({preventScroll:true})}
function bookCard(b){
 const items=library.items.filter(i=>i.book===b.id), completed=items.filter(i=>i.state==='done').length
 return `<button class="book ${b.color}" data-action="book" data-id="${b.id}"><span class="book-cover" aria-hidden="true"><span class="book-icon">${bookIcon(b)}</span></span><strong>${esc(b.title)}${b.pinned?' ★':''}</strong><small>${completed} of ${items.length} completed</small><progress aria-label="Book completion" max="${items.length||1}" value="${completed}"></progress></button>`
}
function homeShelf(books){
 if(!books.length)return empty('Start a book for a topic you want to keep exploring.')
 return document.documentElement.dataset.reactShelf==='1'
  ? '<div id="react-shelf"></div>'
  : `<div class="books">${books.map(bookCard).join('')}</div>`
}
function projectShelf(){
 if(document.documentElement.dataset.reactShelf!=='1')return
 const host=document.querySelector('#react-shelf')
 const books=host?active().slice(0,4).map(b=>{
  const items=library.items.filter(i=>i.book===b.id)
  return {id:b.id,title:b.title,color:b.color,icon:bookIcon(b),pinned:!!b.pinned,total:items.length,completed:items.filter(i=>i.state==='done').length}
 }):[]
 document.dispatchEvent(new CustomEvent('link-notes:bookshelf',{detail:host?{host,books}:null}))
}
function row(i,review=false){
 const symbol={YouTube:'▶',Instagram:'◎',LinkedIn:'in',Web:'↗',Note:'≡',Photo:'▨'}[i.platform]||'↗'
 const date=new Date(i.created*1000).toLocaleDateString(undefined,{month:'short',day:'numeric'})
 return `<article class="row">${i.mime ? `<img class="item-thumb" src="/api/items/${i.id}/attachment" alt="" loading="lazy">` : i.thumbnail_mime ? `<img class="item-thumb" src="/api/items/${i.id}/thumbnail" alt="" loading="lazy">` : `<span class="symbol ${esc(i.platform)}" aria-hidden="true">${symbol}</span>`}<div class="row-data">${btn(i.title,'item',i.id)}<small>${esc(i.platform)} · ${esc(get(library.books,i.book)?.title||'Smart Inbox')} · ${date}${i.favorite?' · ★':''}</small>${processingLabel(i.job)?`<small class="processing">${processingLabel(i.job)}</small>`: ''}${i.summary?`<small>${esc(i.summary)}</small>`:''}</div>${review?`<div class="actions">${btn('Snooze','snooze',i.id)}${btn('Dismiss','dismiss',i.id)}${btn('Done','done',i.id)}</div>`:`<span class="pill">${esc(i.state)}</span>`}</article>`
}
function itemList(items,msg='No saved items match these filters.',review=false,layout='list'){
 return items.length?`<div class="${layout}">${items.map(i=>row(i,review)).join('')}</div>`:empty(msg)
}
function taskList(tasks,msg='No tasks yet.'){
 return tasks.length?`<div class="list">${tasks.map(t=>`<div class="row"><input type="checkbox" data-task="${t.id}" aria-label="Complete ${esc(t.title)}" ${t.done?'checked':''}><div class="row-data">${btn(t.title,'task',t.id)}<small>${esc(t.due||'No due date')}</small></div></div>`).join('')}</div>`:empty(msg)
}
function home(){
 const stats=[['Saved items',library.items.length],['Books',active().length],['Unread',library.items.filter(i=>i.state==='unread').length],['Completed',library.items.filter(i=>i.state==='done').length]]
 const upcoming=library.tasks.filter(t=>!t.done&&t.due).sort((a,b)=>a.due.localeCompare(b.due)).slice(0,3)
 return `<div class="intro"><span class="eyebrow">${today()}</span><h1>Welcome, ${esc(library.user.name.split(' ')[0])}.</h1><p class="muted">A place for everything worth coming back to.</p></div><section class="hero"><span class="eyebrow">Quick save</span><h2>Give a good link a home.</h2><form class="quick" data-form="quick"><input name="url" aria-label="URL to save" required placeholder="Paste a link from anywhere…"><button class="lime">Save link ↗</button></form></section><div class="stats">${stats.map(([name,count])=>`<div><strong>${count}</strong><small>${name}</small></div>`).join('')}</div><div class="dashboard"><div class="stack"><section>${heading('Your books',btn('+ New book','edit-book'))}${homeShelf(active().slice(0,4))}</section><section>${heading('Recent saves',btn('View all →','nav','items'))}${itemList(library.items.slice(0,5),'Saved links, notes and photos will appear here.')}</section></div><div class="stack"><section>${heading('Today’s review',btn('Open →','nav','review'))}${itemList(due().slice(0,3),'You’re caught up. Unread and favorite saves come back after 1, 3 and 7 days.')}</section><section>${heading('Upcoming tasks',btn('View tasks →','nav','tasks'))}${taskList(upcoming,'No dated tasks yet.')}</section></div></div>`
}
function scoped(){return library.items.filter(i=>view==='book'?i.book===book:view==='inbox'?i.book===null:true)}
function matches(){
 const semantic=filters.semanticIds
 const terms=(filters.query||'').trim().toLowerCase().split(/\s+/).filter(Boolean)
 const items=scoped().map(i=>{
  const fields=[i.title,i.content,i.summary,i.tags,i.url,get(library.books,i.book)?.title].map(v=>String(v??'').toLowerCase())
  return {i,score:terms.reduce((n,t)=>n+(fields[0].includes(t)?2:0)+(fields.some(f=>f.includes(t))?1:0),0),match:terms.every(t=>fields.some(f=>f.includes(t)))}
 }).filter(({i,match})=>(semantic?semantic.includes(i.id):match)&&(!filters.platform||filters.platform===i.platform)&&(!filters.status||filters.status===i.state)&&(!filters.favorite||i.favorite)&&(!filters.date||i.created*1000>=new Date(filters.date+'T00:00:00').getTime())&&(!filters.tag||i.tags.toLowerCase().includes(filters.tag.toLowerCase())))
 items.sort((a,b)=>semantic?semantic.indexOf(a.i.id)-semantic.indexOf(b.i.id):({old:a.i.created-b.i.created||a.i.id-b.i.id,relevance:b.score-a.score,fav:b.i.favorite-a.i.favorite}[filters.sort]||0))
 return itemList(items.map(({i})=>i),undefined,false,grid?'grid':'list')
}
function browse(b){
 const platforms=[...new Set(scoped().map(i=>i.platform))].sort()
 return `${heading(b?.title||nav[view][1],btn(b?'Edit book':'+ Add item',b?'edit-book':'capture',b?.id||'',b?'':'primary'),true)}<p class="muted">${esc(b?.description||(view==='inbox'?'Saves waiting to find a book.':'Browse links, notes and photos.'))}</p>${b?`<div class="toolbar">${btn('+ Add item','capture','','primary')}${btn('Book Brief','brief',b.id)}${btn('Ask this book','ask-book',b.id)}${btn('Export Markdown','markdown',b.id)}${btn('Print / PDF','print')}</div>`:''}<div class="toolbar" id="filters">${input('query',filters.query,'id="search" type="search" aria-label="Search saved items" placeholder="Search saved items…"')}${opt('platform',[['','All platforms'],...platforms.map(p=>[p,p])],filters.platform,'Platform')}${opt('status',[['','Any status'],...states.map(s=>[s,s])],filters.status,'Reading status')}${opt('sort',[['','Newest'],['old','Oldest'],['relevance','Relevance'],['fav','Favorites first']],filters.sort,'Sort')}${input('date',filters.date,'type="date" aria-label="Saved from date"')}${input('tag',filters.tag,'aria-label="Filter tags" placeholder="Filter tags"')}<label>${check('favorite',filters.favorite,'Favorites')}</label>${btn('Search by meaning','semantic')}${btn(grid?'List view':'Grid view','grid')}</div><div id="results">${matches()}</div>`
}
function body(b){
 if(view==='home')return home()
 if(view==='books'||(view==='book'&&!b))return `${heading('My Books',btn('+ New book','edit-book','','primary'),true)}${active().length?`<div class="books">${active().map(bookCard).join('')}</div>`:empty('Create a book from scratch or choose a starter template.')}${library.books.some(b=>b.archived)?`<div class="toolbar"><h2>Archived</h2></div><div class="books">${library.books.filter(b=>b.archived).map(bookCard).join('')}</div>`:''}`
 if(['book','items','inbox'].includes(view))return browse(b)
 if(view==='review')return heading('Daily Review','',true)+itemList(due(),'No items are due for review.',true)
 if(view==='tasks')return heading('Tasks',btn('+ New task','task','','primary'),true)+taskList(library.tasks)
 if(view==='ask')return `${heading('Ask Your Book','',true)}<div class="stack"><p class="muted">Ask a question across your books and inspect the saved excerpts behind the response.</p><div class="panel">${form('ask',label('Scope',opt('book',[['','All books and Inbox'],...bookChoices().slice(1)],scope))+label('Question',text('question',question,'required maxlength="800" placeholder="What did I save about…?"')),'Find sources')}</div>${result?`<p>${esc(result.mode==='extractive'?result.message:result.mode==='ollama'?'Ollama answer':'Hosted model answer')}</p>${result.answer?`<p class="assistant-answer">${esc(result.answer)}</p>`:result.mode!=='extractive'?`<p>${esc(result.message)}</p>`:''}${result.citations.map(c=>`<article class="panel prose"><p>${esc(c.excerpt)}</p><small>${esc(c.provenance||'Saved source')}</small> ${btn(c.title,'item',c.id)}</article>`).join('')}`:''}</div>`
 return `${heading('Settings','',true)}<div class="stack"><p class="muted">${esc(library.user.email)}</p><div class="actions">${btn('Switch theme','theme')}${btn('Export library JSON','export')}${btn('Sign out','logout')}${btn('Delete account','delete-account','','danger')}</div></div>`
}
function render(){
 const b=get(library.books,book)
 root.innerHTML=`<div class="layout"><aside id="sidebar">${brand}<nav class="nav" aria-label="Workspace">${Object.entries(nav).filter(([id])=>id!=='settings').map(([id,[icon,name]])=>`<button data-action="nav" data-id="${id}" ${view===id?'aria-current="page"':''}><span class="icon" aria-hidden="true">${icon}</span>${name}</button>`).join('')}</nav><div class="nav"><span class="eyebrow">Your books</span>${active().slice(0,7).map(b=>btn(b.title,'book',b.id)).join('')}${btn('+ New book','edit-book')}</div><div class="nav aside-foot">${btn('⚙  Settings','nav','settings')}</div></aside><div><header><button class="mobile" data-action="menu" aria-expanded="false" aria-controls="sidebar" aria-label="Toggle navigation">☰</button><strong class="crumb">${esc(view==='book'?b?.title||'My Books':nav[view][1])}</strong><div class="actions">${btn('⌕ Search','search')}${btn('+ Save','capture','','primary')}${btn(library.user.name.slice(0,2).toUpperCase(),'nav','settings','mint')}</div></header><main id="main" tabindex="-1" class="content">${body(b)}</main></div></div>`
 projectShelf()
}
function open(title,html){
 modal.innerHTML=heading(title,btn('Close','close'))
 modal.querySelector('h2').id='dialog-title'
 modal.setAttribute('aria-labelledby','dialog-title')
 modal.insertAdjacentHTML('beforeend',html)
 if(!modal.open)modal.showModal()
}
function capture(kind='link'){
 const fields=input('kind',kind,'type="hidden"')+label('Save to',opt('book',bookChoices(),view==='book'?book:''))+(kind==='link'?label('URL',input('url','','required placeholder="https://…"')):'')+label('Title',input('title','','maxlength="200"'))+(kind==='photo'?label('Photo',input('attachment','','type="file" accept="image/png,image/jpeg,image/webp" required')):'')+(kind==='link'?label('Source type',opt('provenance',[['caption','Caption or description'],['transcript','User-provided transcript']],'caption')):'')+label(kind==='note'?'Note':'Source text',text('content','',kind==='note'?'maxlength="30000" required':'maxlength="30000"'))
 open('Add to your library',`<div class="toolbar">${['link','note','photo'].map(k=>btn({link:'Link',note:'Note',photo:'Photo'}[k],'capture-type',k,k===kind?'primary':'')).join('')}</div>`+form('capture',fields,'Save item'))
}
const templates={'Placement Prep':'Track applications and interview practice.','Japan Trip':'Collect places to visit and travel planning notes.','Recipes':'Keep dishes, ingredients and cooking notes.','Fitness Routines':'Save workouts and training ideas.','Study Notes':'Collect sources and revision notes.'}
function editBook(b){
 open(b?'Edit book':'New book',form('book',(b?'':label('Starter template',opt('template',[['','Start from scratch'],...Object.keys(templates).map(t=>[t,t])],'')))+label('Title',input('title',b?.title,'required maxlength="100"'))+label('Description',text('description',b?.description,'maxlength="500"'))+label('Cover color',opt('color',colors.map(c=>[c,c]),b?.color||'rose','Cover color'))+label('Book icon',opt('icon',[['','Automatic'],...Object.entries(icons).map(([key,glyph])=>[key,glyph+' '+key])],b?.icon,'Book icon'))+label('',check('pinned',b?.pinned,'Pin book'))+(b?label('',check('archived',b.archived,'Archive book'))+btn('Delete book','delete-book',b.id,'danger'):''),b?'Save changes':'Create book',b?.id))
}
function editItem(i){
 const provenance={'authorized transcript':'Authorized YouTube transcript','authorized post':'Authorized LinkedIn post','authorized caption':'Authorized Instagram caption',article:'Article text',caption:'Based on caption or description',transcript:'User-provided transcript',metadata:'Page metadata only',note:'Personal note'}[i.provenance]||i.provenance
 let fields=`<p class="muted">${esc(i.platform)} · ${esc(provenance)}${i.job==='queued'?' · Metadata pending':i.job==='failed'?' · Metadata unavailable':''}</p>`
 if(i.source_url)fields+=`<p class="muted">Extracted from <a href="${esc(i.source_url)}" target="_blank" rel="noopener noreferrer">${esc(i.source_url)}</a></p>`
 if(i.metadata_description&&i.metadata_description!==i.content)fields+=`<p class="muted">${esc(i.metadata_description)}</p>`
 fields+=`<div class="actions">${btn('Item insights','insights',i.id)}${['Instagram','LinkedIn','YouTube'].includes(i.platform)?btn('Import authorized source','source-import',i.id):''}${i.job==='failed'?btn('Retry extraction','retry',i.id):''}${i.job==='queued'?btn('Refresh status','item-refresh',i.id):''}</div>`
 if(i.mime)fields+=`<img src="/api/items/${i.id}/attachment" alt="${esc(i.content||i.title)}">`
 if(i.url)fields+=`<a href="${esc(i.url)}" target="_blank" rel="noopener noreferrer">Open original source ↗</a>`
 fields+=label('Title',input('title',i.title,'required maxlength="200"'))+label('Book',opt('book',bookChoices(),i.book))+label('Reading status',opt('state',states.map(s=>[s,s]),i.state))
 if(i.kind==='link')fields+=label('Manual source type',opt('provenance',[['','Keep current type'],['caption','Caption or description'],['transcript','User-provided transcript']],''))
 fields+=label('Source text',text('content',i.content,'maxlength="30000"'))+label('Summary (local extracts or your text)',text('summary',i.summary,'maxlength="10000"'))
 if(!i.content)fields+='<p class="muted">Insufficient source text for an extractive summary. Add a caption or transcript.</p>'
 fields+=label('',check('regenerate',false,'Regenerate from source text'))+label('Tags',input('tags',i.tags,'maxlength="250"'))+label('',check('favorite',i.favorite,'Favorite'))+btn('Delete item','delete-item',i.id,'danger')
 open(i.title,form('item',fields,'Save changes',i.id))
}
function editTask(t){
 open(t?'Edit task':'New task',form('task',label('Task',input('title',t?.title,'required maxlength="200"'))+label('Due date',input('due',t?.due,'type="date"'))+(t?btn('Delete task','delete-task',t.id,'danger'):''),'Save task',t?.id))
}
function download(name,content,type){
 const link=document.createElement('a')
 link.href=URL.createObjectURL(new Blob([content],{type}))
 link.download=name
 link.click()
 setTimeout(()=>URL.revokeObjectURL(link.href),1000)
}
function search(){go('items');document.querySelector('#search').focus()}
const deletion={book:['books','Its saved items will move to Smart Inbox.'],item:['items','Its source text and attachment will be removed.'],task:['tasks','This task will be permanently removed.'],account:['account','Your books, saves and tasks will be permanently removed.']}
async function act(el){
 const {action,id}=el.dataset
 const b=library?get(library.books,id):null
 if(action.startsWith('delete-')){
  const target=action.slice(7)
  open('Delete '+target+'?',`<div class="stack"><p>${deletion[target][1]}</p><div class="actions end">${btn('Cancel','close')}${btn('Delete','confirm-'+target,id,'danger')}</div></div>`)
  return
 }
 if(action.startsWith('confirm-')){
  const target=action.slice(8)
  await api(deletion[target][0]+(id?'/'+id:''),'DELETE')
  modal.close()
  if(target==='account'){library=undefined;auth()}
  else {if(target==='book')view='books';await refresh()}
  say('Deleted.')
  return
 }
 switch(action){
  case 'signin':auth();break
  case 'signup':auth(true);break
  case 'demo':el.disabled=true;try{await api('demo','POST');view='home';await refresh()}finally{el.disabled=false}break
  case 'logout':await api('logout','POST');library=undefined;auth();break
  case 'nav':go(id);break
  case 'book':go('book',id);break
  case 'ask-book':go('ask',id);break
  case 'menu':el.setAttribute('aria-expanded',document.querySelector('aside').classList.toggle('open'));break
  case 'search':search();break
  case 'capture':capture();break
  case 'capture-type':capture(id);break
  case 'edit-book':editBook(b);break
  case 'item':editItem(get(library.items,id));break
  case 'task':editTask(get(library.tasks,id));break
  case 'close':modal.close();break
  case 'grid':grid=!grid;render();break
  case 'theme':localStorage.setItem('ln-theme',document.documentElement.classList.contains('dark')?'light':'dark');theme();break
  case 'print':window.print();break
  case 'export':download('link-notes.json',JSON.stringify(library,null,2),'application/json');break
  case 'brief':{
   const brief=await api('books/'+id+'/brief')
   open(b.title+' brief',`<div class="stack"><p>${brief.total} saved · ${brief.unread} unread · ${brief.completed} done</p><p>${brief.themes.length?'Themes from saved text: '+esc(brief.themes.join(', ')):'Save a note or article to identify themes.'}</p><h3>Recent saves</h3><div class="actions">${brief.recent.map(item=>btn(item.title,'item',item.id)).join('')}</div></div>`)
   break
  }
  case 'semantic':{
   if(!filters.query?.trim()){document.querySelector('#search').focus();say('Enter a search phrase.');break}
   const current=filters, searchText=current.query
   el.disabled=true
   try{
    const found=await api('search','POST',{question:searchText,book:view==='book'?book:null,inbox_only:view==='inbox'})
    if(filters===current&&current.query===searchText){filters.semanticIds=found.ids;document.querySelector('#results').innerHTML=matches()}
   }finally{el.disabled=false}
   break
  }
  case 'source-import':{
   const item=get(library.items,id)
   const field={YouTube:['Caption track ID (optional)',''],Instagram:['Authorized media ID','required inputmode="numeric"'],LinkedIn:['LinkedIn API version (YYYYMM)','required inputmode="numeric"']}[item.platform]
   open('Import authorized source',form('source-import',`<p class="muted">Use a token you are authorized to use. This replaces the saved source text and summary. The token is sent only to ${esc(item.platform)} and is never stored.</p>`+label('Access token',input('token','','type="password" required autocomplete="off" maxlength="4096"'))+label(field[0],input('reference','',field[1]+' maxlength="240"')),'Import source',id))
   break
  }
  case 'retry':await api('items/'+id+'/retry','POST');await refresh();editItem(get(library.items,id));say('Extraction queued.');break
  case 'item-refresh':await refresh();editItem(get(library.items,id));break
  case 'insights':{
   el.disabled=true
   try{
    const insights=await api('items/'+id+'/insights','POST')
    open('Item insights',`<div class="stack"><p class="muted">${esc({extractive:'Extractive analysis',ollama:'Ollama analysis',hosted:'Hosted model analysis'}[insights.mode])} · ${esc(insights.source.type)}</p>${insights.source.url?`<a href="${esc(insights.source.url)}" target="_blank" rel="noopener noreferrer">Open source</a>`:''}<p class="prose">${esc(insights.summary||'Add source text to analyze this item.')}</p>${insights.detailed?`<details><summary>Detailed summary</summary><p class="prose">${esc(insights.detailed)}</p></details>`:''}${insights.takeaways.length?`<ul>${insights.takeaways.map(line=>`<li>${esc(line)}</li>`).join('')}</ul>`:''}${insights.tags.length?`<p>Suggested tags: ${esc(insights.tags.join(', '))}</p>`:''}${insights.books.length?`<div><h3>Suggested books</h3><div class="actions">${insights.books.map(book=>btn(book.title,'file-insight',id+':'+book.id)).join('')}</div></div>`:''}${insights.duplicates.length?`<div><h3>Possible duplicate saves</h3><div class="actions">${insights.duplicates.map(item=>btn(item.title,'item',item.id)).join('')}</div></div>`:''}${insights.related.length?`<div><h3>Related saves</h3><div class="actions">${insights.related.map(item=>btn(item.title,'item',item.id)).join('')}</div></div>`:''}${insights.suggestions.length?`<div><h3>Suggested tasks</h3>${insights.suggestions.map(item=>`<p>${btn(item.title+(item.due?' · '+item.due:''),'suggest-task',JSON.stringify(item))}</p>`).join('')}</div>`:''}${btn('Back to item','item',id)}</div>`)
   }finally{el.disabled=false}
   break
  }
  case 'file-insight':{
   const [item,target]=id.split(':').map(Number)
   await api('items/'+item,'PATCH',{book:target});modal.close();await refresh();say('Moved to book.');break
  }
  case 'suggest-task':{const task=JSON.parse(id);open('Review suggested task',form('task',label('Task',input('title',task.title,'required maxlength="200"'))+label('Due date',input('due',task.due,'type="date"')),'Create task'));break}
  case 'markdown':{
   const items=library.items.filter(i=>i.book===b.id)
   download('link-notes-book.md',[`# ${b.title}`,b.description,...items.map(i=>[`## ${i.title}`,i.url,i.summary,i.content].filter(Boolean).join('\n\n'))].join('\n\n'),'text/markdown')
   break
  }
  case 'snooze':case 'dismiss':case 'done':await api(`items/${id}/review/${action}`,'POST');await refresh();say('Review updated.');break
 }
}
function attachment(file){
 if(file.size>5*1024*1024)throw new Error('Choose an image up to 5 MB.')
 return new Promise((resolve,reject)=>{
  const reader=new FileReader()
  reader.onload=()=>resolve(String(reader.result).split(',')[1])
  reader.onerror=()=>reject(new Error('This image could not be read.'))
  reader.readAsDataURL(file)
 })
}
async function submit(f){
 const {form:kind,id}=f.dataset,v=Object.fromEntries(new FormData(f))
 if(['login','register'].includes(kind)){
  await api(kind,'POST',v);view=kind==='register'?'books':'home';await refresh()
  if(kind==='register')editBook()
 }
 if(kind==='quick'||kind==='capture'){
  const payload=kind==='quick'?{kind:'link',url:v.url}:{...v,book:Number(v.book)||null,attachment:v.attachment?await attachment(v.attachment):''}
  const item=await api('items','POST',payload)
  if(modal.open)modal.close()
  await refresh()
  if(item.duplicate)editItem(get(library.items,item.id))
  say(item.duplicate?'Already in your library.':'Saved to your library.')
 }
 if(kind==='book'){
  const saved=await api(id?'books/'+id:'books',id?'PUT':'POST',{title:v.title,description:v.description,color:v.color,icon:v.icon,pinned:!!v.pinned,archived:!!v.archived})
  modal.close();view='book';book=Number(id||saved.id);filters={};await refresh();say('Book saved.')
 }
 if(kind==='item'){
  const old=get(library.items,id)
  const changes={title:v.title,content:v.content,tags:v.tags,state:v.state,book:Number(v.book)||null,favorite:!!v.favorite}
  if(!v.regenerate&&(v.content===old.content||v.summary!==old.summary))changes.summary=v.summary
  if(v.provenance)changes.provenance=v.provenance
  else if(old.kind==='link'&&old.content!==v.content)changes.provenance='caption'
  await api('items/'+id,'PATCH',changes);modal.close();await refresh();say('Item updated.')
 }
 if(kind==='source-import'){
  await api('items/'+id+'/import-source','POST',v);await refresh();editItem(get(library.items,id));say('Authorized source imported.')
 }
 if(kind==='task'){
  await api(id?'tasks/'+id:'tasks',id?'PUT':'POST',{title:v.title,due:v.due||null,done:!!get(library.tasks,id)?.done})
  modal.close();await refresh();say('Task saved.')
 }
 if(kind==='ask'){
  scope=v.book;question=v.question
  result=await api('ask','POST',{question,book:Number(scope)||null});render()
 }
}
document.addEventListener('click',e=>{const el=e.target.closest('[data-action]');if(el)act(el).catch(error=>say(error.message))})
document.addEventListener('keydown',e=>{if(!library||modal.open||e.target.matches('input,textarea,select,[contenteditable]'))return
 if(e.key==='/'||((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k')){e.preventDefault();search()}
 if(e.key.toLowerCase()==='n'&&!e.ctrlKey&&!e.metaKey&&!e.altKey){e.preventDefault();capture()}})
document.addEventListener('input',e=>{
 const el=e.target
 if(!el.closest('#filters'))return
 if(el.name==='query')delete filters.semanticIds
 filters[el.name]=el.type==='checkbox'?el.checked:el.value
 document.querySelector('#results').innerHTML=matches()
})
document.addEventListener('change',e=>{
 const el=e.target
 if(el.name==='template'&&el.value){el.form.elements.title.value=el.value;el.form.elements.description.value=templates[el.value]}
 if(el.dataset.task){
  const t=get(library.tasks,el.dataset.task)
  api('tasks/'+t.id,'PUT',{title:t.title,due:t.due||null,done:el.checked}).then(refresh).catch(error=>{el.checked=!!t.done;say(error.message)})
 }
})
document.addEventListener('submit',async e=>{
 const f=e.target
 if(!f.dataset.form)return
 e.preventDefault()
 const button=e.submitter||f.querySelector('button:not([type])'), error=f.querySelector('.form-error')
 if(button?.disabled)return
 if(button)button.disabled=true
 if(error)error.textContent=''
 try{await submit(f)}catch(e){if(error)error.textContent=e.message;else say(e.message)}finally{if(button)button.disabled=false}
})
root.innerHTML=loadingLibrary()
refresh().catch(error=>{auth();if(error.status!==401)say(error.message)})
