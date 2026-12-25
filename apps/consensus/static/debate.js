'use strict';
const byId = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"']/g, c => ({
  '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'
})[c]);
const values = Object.values;
const roles = ['A','B'];
const modal = byId('modal');
const labels = {
  for:'For', against:'Against', mixed:'Both sides', open:'Open',
  agreement_for:'Both profiles · For', agreement_against:'Both profiles · Against',
  split:'Profiles differ', accepted:'Accepted', rejected:'Rejected', contested:'Conflicting',
  standing:'Stands', blocked:'Blocked', waiting:'Pending', undercut:'Undercut',
  supports:'Supports', attacks:'Opposes'
};
let S, tab = 'Arguments', editing, busy = false;

function tag(status, prefix='') {
  return `<span class="tag ${esc(status)}">${esc(prefix)}${esc(labels[status] || status)}</span>`;
}
function button(action, name, key='', cls='light') {
  return `<button type="button" class="${cls}" data-do="${action}" data-id="${esc(key)}">${esc(name)}</button>`;
}
function review(key) {
  return button('review', key.startsWith('p') ? 'Assess premise' : 'Assess inference', key, 'inline');
}
function alertUser(message) {
  const box=byId(modal.open?'error':'notice');
  box.textContent=message;
  if (!modal.open) box.scrollIntoView({block:'nearest'});
}
async function submit(change, nextTab=tab) {
  if (busy) return;
  busy = true;
  try {
    const response=await fetch('/api/event', {
      method:'POST', headers:{'Content-Type':'application/json',
        'X-Debate-Token':document.querySelector('meta[name=session]').content},
      body:JSON.stringify({...change, base:S.revision})
    });
    const data=await response.json();
    if (!response.ok) throw Error(data.error);
    S=data;
    modal.close();
    tab=nextTab;
    render();
  } catch(e) {alertUser(e.message)} finally {busy=false}
}
function nameOf(key) {
  return S.premises[key]?.text || S.arguments[key]?.warrant;
}
function heading() {
  let stage='';
  if (S.stage!==null) {
    const lines=[
      ['Boarding log','1,000 → 1,200 boardings. The number of distinct riders is unknown.'],
      ['Rider register','500 → 600 reported riders. Each ID was counted as a person.'],
      ['Corrected register','100 people were counted twice. The revised count is 500 in both years.']
    ];
    const [title,detail]=lines[S.stage];
    stage=`<div class="line stage">
      <div class="desc"><div class="eyebrow">Trial evidence · ${S.stage+1} of 3</div>
      <strong>${title}</strong><small>${detail}</small></div>
      ${S.next_release ? button('advance', S.stage ? 'Apply correction →' : 'Add rider count →','','') :
        button('demo','Replay in a new case ↻','','')}</div>`;
  }
  byId('heading').innerHTML=`<div class="eyebrow">${S.active.toUpperCase()} &nbsp; / &nbsp; Fictional debate &nbsp; / &nbsp; Revision ${S.history.length}</div>
    <h1>${esc(S.question)}</h1>${stage}`;
}
function crux(c,i) {
  const positions=state=>roles.map(r=>esc(S.profiles[r])+' · '+labels[c.alternatives[state][r]]).join(' &nbsp; / &nbsp; ');
  return `<div class="reason"><div class="eyebrow">${c.kind==='warrant'?'Inference':'Premise'} · ${c.id.toUpperCase()}</div>
    <p class="${i===0?'lead':''}">${esc(c.text)}</p>
    <div class="impact"><span>If accepted</span><span>${positions('accepted')}</span>
    <span>If rejected</span><span>${positions('rejected')}</span></div>
    <div class="fine">Changes support for ${c.affected.map(a=>a.toUpperCase()).join(', ')}</div>
    <div>${review(c.id)}</div></div>`;
}
function revisionLabel(hash) {
  return hash ? 'revision '+esc(hash.slice(0,12)) : 'unknown revision';
}
function sourceComparison(label,sources) {
  const excerpts=sources.map(s=>
    `<small>${esc(s.id.toUpperCase())} · ${esc(s.title)} · ${esc(labels[s.direction])}</small>
     <blockquote>${esc(s.quote)}</blockquote>`).join('');
  return `<div><strong>${label}</strong>${excerpts||'<small>No source linked.</small>'}</div>`;
}
function reviewChange(group) {
  const [n]=group;
  const cards=n.premises.map(id=>{
    let status='';
    if(n.kind==='upstream') {
      const usesEarlier=n.source_paths.some(([first])=>{
        const [question,source]=first.split('/');
        return question===S.active && S.sources[source]?.claim===id;
      });
      status=usesEarlier?'This pinned copy still uses earlier evidence.':'Only the upstream source list changed for this copy.';
    }
    return `<div>${button('locate','View '+id.toUpperCase()+' evidence',id,'inline')}
      ${status?`<small>${status}</small>`:''}
      <small>Local source rule · ${esc(labels[S.facts[id]])}</small></div>`;
  }).join('');
  const paths=n.paths.map((path,i)=>{
    const pins=n.path_revisions[i].map(revisionLabel).join(' → ');
    return `<small>${esc(path.join(' → ').toUpperCase())}</small>
      ${pins?`<small>Pinned at ${pins}</small>`:''}`;
  }).join('');
  const start=`<section class="sub"><strong>${esc(nameOf(n.premise))}</strong>`;
  if(n.kind==='incomplete') {
    return `${start}<p>Incomplete source history. Check the recorded links before relying on this premise.</p>${paths}${cards}</section>`;
  }
  const assessment=n.kind==='assessment';
  const cause=assessment ? group.map(item=>{
    const state=S.reviews[item.profile][item.premise].state;
    const judgment=state==='open'?'undecided':state;
    const when=item.replacements.length?'before correction':'before evidence was added';
    return `<p>${esc(S.profiles[item.profile])} · ${esc(judgment)} ${when} · ${revisionLabel(item.revision)}</p>`;
  }).join('') : `<p>The sources for ${esc((n.case+'/'+n.claim).toUpperCase())} changed.
    Pinned copies do not update automatically.</p>`;
  const links=[...n.source_paths,...n.replacements].map(path=>
    `<small>${esc(path.join(' → ').toUpperCase())}</small>`).join('');
  return `${start}${cause}${paths}${links}
    ${sourceComparison(assessment?'At assessment':'When copied',n.before)}
    ${sourceComparison(assessment?'Now':'Now upstream',n.current)}
    ${cards}</section>`;
}
function reviewEarlierEvidence() {
  if(!S.review_notices.length) return '';
  const affected=new Set();
  const groups=new Map();
  for(const n of S.review_notices) {
    n.premises.forEach(id=>affected.add(id));
    // Share excerpts only when both assessments had the same sources available.
    const key=n.kind==='assessment' ? [n.premise,...n.before.map(s=>s.id)].join('|') : n;
    if(!groups.has(key)) groups.set(key,[]);
    groups.get(key).push(n);
  }
  return `<details class="earlier"><summary>Review earlier evidence · ${affected.size} premise${affected.size===1?'':'s'}</summary>
    ${[...groups.values()].map(reviewChange).join('')}</details>`;
}
function overrides(id) {
  return roles.map(role=>{
    const snapshot=S.review_snapshots[role][id];
    const state=S.inputs[role][id];
    if(!snapshot || state===S.facts[id]) return '';
    return `<p class="fine"><strong>${esc(S.profiles[role])} · ${esc(labels[state])}</strong>
      at ${revisionLabel(snapshot.revision)}. Source rule now · ${esc(labels[S.facts[id]])}.</p>`;
  }).join('');
}
function analysis() {
  const last=S.history.at(-1);
  const reopened=last.reopened ? '<div class="sub"><strong>Agreement reopened</strong><p>One or more supporting arguments changed. Review the previous positions in History.</p></div>':'';
  const common=Object.entries(S.common).map(([k,v])=>`<p><small>${k.toUpperCase()} · Both ${v==='accepted'?'accept':'reject'}</small><br>${esc(nameOf(k))}</p>`).join('');
  const derived=Object.entries(S.derived_matches).map(([k,v])=>`<p><small>${k.toUpperCase()} · ${v==='accepted'?'Supported':'Opposed'} by active links</small><br>${esc(nameOf(k))}</p>`).join('');
  const top=S.cruxes[0];
  const positions=roles.map(r=>{
    const v=S.views[r];
    const ids=Object.values(v.reasons).flat().map(x=>x.toUpperCase()).join(', ');
    return `<div class="line"><strong>${esc(S.profiles[r])}</strong>${tag(v.stance)}</div><small>${ids?'Based on '+ids:'No standing argument on the question'}</small>`;
  }).join('');
  byId('analysis').innerHTML=`
    <div class="analysis">
      <div class="eyebrow">Simulated positions</div>
      <div class="lead">${labels[S.outcome]}</div>
      ${reviewEarlierEvidence()}
      ${positions}${reopened}
      ${derived?`<details class="details"><summary>Matches using source defaults (${Object.keys(S.derived_matches).length})</summary><p>At least one profile follows the active sources. A shared assessment is still missing.</p>${derived}</details>`:''}
      <details class="details"><summary>Matching explicit assessments (${Object.keys(S.common).length})</summary>${common || '<p>No shared assessment yet.</p>'}</details>
    </div>
    <div class="analysis crux"><h2>${top ? 'What could change?' : 'No single crux yet'}</h2>
      ${top?crux(top,0):'<p>There is no open or disputed input that changes which arguments stand on its own.</p>'}
      ${S.cruxes.length>1?`<details class="details"><summary>Other candidates (${S.cruxes.length-1})</summary>${S.cruxes.slice(1).map((c,i)=>crux(c,i+1)).join('')}</details>`:''}
      <details class="details"><summary>How this works</summary>
      <p>Each argument requires all its premises, an accepted inference and no standing challenge. Opposing arguments can both stand.</p>
      <p>We vary one disputed or open input for both perspectives, holding the rest fixed. Direct switches between for and against rank first, followed by the number of changed positions and arguments affected. This tests sensitivity. No actual vote is predicted.</p></details>
    </div>`;
}
function assessmentList(id) {
  return roles.map(r=>{
    const item=S.reviews[r][id];
    const inherited=id.startsWith('p') && (!item || item.state==='inherit');
    const basis=inherited?'Source rule · No explicit assessment':item?'Explicit assessment':'No assessment yet';
    return `<div class="reason"><div>${tag(S.inputs[r][id], S.profiles[r]+' · ')}</div>
      <small>${basis}${item?' · '+esc(item.reason):''}</small></div>`;
  }).join('');
}
function argumentCard(a) {
  const verdicts=roles.map(r=>tag(S.views[r].outcomes[a.id].status,S.profiles[r]+' · ')).join('');
  const basis=roles.map(r=>{
    const result=S.views[r].outcomes[a.id];
    const reasons=[];
    if(result.attacks.length) reasons.push('Undercut by '+result.attacks.join(', ').toUpperCase());
    if(result.blocked.length) reasons.push('Rejected requirements · '+result.blocked.join(', '));
    if(result.missing.length) reasons.push('Unresolved · '+result.missing.join(', '));
    return `<p class="fine">${esc(S.profiles[r])} — ${esc(reasons.join('. ')||'All requirements met.')}</p>`;
  }).join('');
  const refs=a.premises.map(ref=>{
    const k=ref.replace(/^!/,'');
    return `<div class="statement">${button('locate',ref.toUpperCase(),k,'inline')}<span>${ref.startsWith('!')?'Requires rejection of “'+esc(nameOf(k))+'”':esc(nameOf(k))}</span></div>`;
  }).join('');
  return `<article class="card">
    <div class="line"><span class="eyebrow">${a.id.toUpperCase()} · ${a.model_call?'Model proposal '+a.model_call.toUpperCase():'Argument'}</span>
    ${a.target?`<span class="tag attacks">Challenges ${a.target.toUpperCase()}</span>`:tag(a.direction)}</div>
    <h3>${esc(a.title)}</h3>
    <div class="fine">Requires all of</div>${refs}
    <p class="sub"><span class="fine">Inference</span><br>${esc(a.warrant)}</p>
    <div class="statusrow">${verdicts}</div>
    <details class="details"><summary>Reasons &amp; objections</summary>${basis}
      ${a.objection?`<p><strong>Possible objection</strong><br>${esc(a.objection)}</p>`:''}
      ${assessmentList(a.id)}
    </details>
    <div class="line sub">${review(a.id)}${button('challenge','Challenge argument',a.id,'inline')}</div>
  </article>`;
}
function evidenceCard(p) {
  const sources=values(S.sources).filter(s=>s.claim===p.id);
  const quotes=sources.map(s=>`<div class="sub">
    <div class="line"><strong>${s.id.toUpperCase()} · ${esc(s.title)}</strong>
    ${s.replaced_by?`<small>Replaced by ${s.replaced_by.toUpperCase()}</small>`:tag(s.direction)}</div>
    <blockquote>${esc(s.quote)}</blockquote>
    <details><summary>Source text &amp; provenance</summary><blockquote>${esc(s.text)}</blockquote>
      <p class="fine">UTF-8 byte range [${s.start_byte}, ${s.end_byte}) · SHA-256</p><code>${s.text_sha256}</code></details>
    ${s.replaced_by?'':button('replace','Correct this source',s.id,'inline')}
  </div>`).join('');
  return `<article class="card" id="premise-${p.id}" tabindex="-1" aria-labelledby="claim-${p.id}"><div class="line"><span class="eyebrow">Premise · ${p.id.toUpperCase()}</span>${tag(({accepted:'supports', rejected:'attacks'})[S.facts[p.id]] || S.facts[p.id], 'Source links · ')}</div>
    <h3 id="claim-${p.id}">${esc(p.text)}</h3>
    ${p.origin?`<small>Pinned copy of ${esc((p.origin.case+'/'+p.origin.claim).toUpperCase())} at ${revisionLabel(p.origin.revision)}. Changes elsewhere do not update this copy.</small>`:''}
    ${overrides(p.id)}
    ${quotes||'<p class="fine">No source recorded.</p>'}
    <details class="details"><summary>Perspective assessments</summary>${assessmentList(p.id)}</details>
    <div class="line sub">${review(p.id)}${button('source','＋ Add source',p.id,'inline')}</div></article>`;
}
function proposalCard(m) {
  const p=m.proposal;
  return `<article class="card"><small>${m.id.toUpperCase()} · ${esc(m.model)} · ${esc(m.role)}</small>
    ${p?`<h3>${esc(p.title)}</h3><div class="fine">Premises · ${p.premises.join(', ').toUpperCase()}</div>
    <p>${esc(p.warrant)}</p><p><strong>Objection</strong> · ${esc(p.objection)}</p>
    ${m.admitted?'Added for assessment':button('promote','Add for assessment',m.id)}`:`<p>${esc(m.error)}</p>`}</article>`;
}
function history() {
  return S.history.slice().reverse().map((h,i)=>{
    const rows=roles.map(r=>{
      const changes=Object.entries(h.arguments[r]).flatMap(([kind,ids])=>ids.map(id=>
        `<div class="fine">${kind[0].toUpperCase()+kind.slice(1)} ${id.toUpperCase()} · ${esc(S.arguments[id].title)}</div>`));
      return `<div class="reason"><strong>${esc(S.profiles[r])} · ${labels[h.stances[r]]}</strong>
        ${changes.join('')||'<div class="fine">No standing arguments</div>'}</div>`;
    }).join('');
    return `<article class="card"><div class="line"><span class="eyebrow">Revision ${S.history.length-i}</span>${tag(h.outcome)}</div>
      <h3>${esc(h.label)}</h3>${h.reopened?'<strong>Agreement reopened</strong>':''}${rows}
      ${h.reason?`<blockquote>${esc(h.reason)}</blockquote>`:''}
      <small>${esc(new Date(h.recorded_at).toLocaleString())} · ${h.revision.slice(0,12)}</small></article>`;
  }).join('');
}
function render() {
  byId('notice').textContent='';
  heading();
  analysis();
  byId('tabs').innerHTML=['Arguments','Evidence','Models','History'].map(t=>
    `<button data-do="tab" data-id="${t}" aria-pressed="${tab===t}">${t}</button>`).join('');
  let html='';
  const present=values(S.premises).length;
  if(tab==='Arguments') {
    html=`<div class="line"><h2>Cases for and against</h2>${present?button('argument','＋ Argument'):button('premise','＋ Premise')}</div>`+
      (values(S.arguments).map(argumentCard).join('') || `<p>${present?'Link a premise to a conclusion. Then assess the inference for each perspective.':'Start with a premise that someone could accept or reject.'}</p>`);
  } else if(tab==='Evidence') {
    html=`<div class="line"><h2>Premises &amp; sources</h2><div class="tools">${S.library.length?button('library','Find in other questions'):''}${button('premise','＋ Premise')}</div></div>
      <p class="fine">Source links are entered by the operator. Opposing links leave a premise contested regardless of how often either side repeats it.</p>
      <input type="search" aria-label="Search premises and source text" placeholder="Find a premise or source…" id="search">`+
      values(S.premises).map(evidenceCard).join('')+'<p class="fine" id="none" hidden>No matching premise or source.</p>';
  } else if(tab==='Models') {
    html='<h2>Model proposals</h2><p>Only proposals you add enter the debate. Each inference still needs a separate assessment.</p>'+
      (values(S.calls).map(proposalCard).join('') ||
      '<div class="card"><h3>No model calls in this case</h3><p>Offline mode. The fictional debate works without a model.</p><p class="fine">To request local proposals, stop the server and restart with the same log and one <code>--model TAG</code> per installed Ollama model. This sends the active debate to the local service. See the run guide for details.</p></div>');
  } else html=history();
  byId('content').innerHTML=html;
  byId('search')?.addEventListener('input',e=>{
    const words=e.target.value.toLowerCase().split(/\s+/);
    const cards=[...document.querySelectorAll('#content article')];
    cards.forEach(c=>c.hidden=!words.every(w=>c.textContent.toLowerCase().includes(w)));
    byId('none').hidden=cards.some(c=>!c.hidden);
  });
}
const field=(label,name,max=160,value='')=>
  `<label>${label}<input name="${name}" maxlength="${max}" required value="${esc(value)}"></label>`;
const area=(label,name,max=1200,required=true)=>
  `<label>${label}<textarea name="${name}" maxlength="${max}" ${required?'required':''}></textarea></label>`;
const select=(label,name,options)=>
  `<label>${label}<select name="${name}">${Object.entries(options).map(([v,n])=>
    `<option value="${esc(v)}">${esc(n)}</option>`).join('')}</select></label>`;
function show(title,html,save,handler) {
  editing=handler;
  byId('modalHeading').textContent=title;
  byId('fields').innerHTML=html;
  byId('error').textContent='';
  const b=modal.querySelector('[type=submit]');
  b.parentElement.hidden=!save;
  b.textContent=save;
  modal.showModal();
}
function edit(action,key) {
  switch(action) {
    case 'cases':
      return show('Questions',Object.entries(S.cases).map(([id,q])=>
        button('select',id.toUpperCase()+' · '+q,id,id===S.active?'green':'light')).join('')+
        button('demo','Start a fresh bus trial'),'');
    case 'new':
      return show('New question',
        '<p>Set up a fictional debate between two perspectives. Keep personal or restricted data out of this local log.</p>'+
        field('Question with a yes or no answer','question',240)+
        field('First perspective','A',30,'Avery')+field('Second perspective','B',30,'Kit'),
        'Create question',d=>submit({type:'new',question:d.question,profiles:{A:d.A,B:d.B}},'Evidence'));
    case 'premise':
      return show('Add a premise',area('Statement that could support an argument','text',600),
        'Add premise',d=>submit({type:'premise',...d},'Evidence'));
    case 'library': {
      show('Find a prior premise',
        '<label>Search saved questions and excerpts<input id="lookup" type="search"></label><small>Copy a snapshot of the premise and its current sources. Check the scope before using it here. Assessments stay with the original question.</small>'+
        S.library.map((item,i)=>`<article><small>${item.case.toUpperCase()} · ${esc(S.cases[item.case])}</small>
          <h3>${esc(item.text)}</h3>${item.quotes.map(q=>`<blockquote>${esc(q)}</blockquote>`).join('')}
          ${button('reuse','Copy premise',i)}</article>`).join('')+'<p id="noPrior" hidden>No matching premise.</p>','');
      byId('lookup').oninput=e=>{
        const words=e.target.value.toLowerCase().split(/\s+/);
        const cards=[...modal.querySelectorAll('article')];
        cards.forEach(c=>c.hidden=!words.every(w=>c.textContent.toLowerCase().includes(w)));
        byId('noPrior').hidden=cards.some(c=>!c.hidden);
      };
      return;
    }
    case 'source':case 'replace': {
      const prior=action==='replace'?S.sources[key]:null;
      const claim=prior?prior.claim:key;
      return show(prior?'Correct a source':'Link a source',
        `<p>${esc(nameOf(claim))}</p>`+
        (prior?`<p>Replaces ${esc(prior.title)}. The earlier version stays in the record.</p>`:'')+
        field('Source title and attribution','title',180)+area('Source text','text',12000)+
        area('Exact excerpt · leave blank for the whole source','quote',12000,false)+
        select('How does this bear on the premise?','direction',{supports:'Supports',attacks:'Contradicts'}),
        prior?'Record correction':'Add source',d=>submit({type:'source',claim,...d,quote:d.quote||d.text,supersedes:prior?.id||null},'Evidence'));
    }
    case 'argument':case 'challenge': {
      const against=action==='challenge';
      const options=values(S.premises).map(p=>`<label class="literal">
        <select name="${p.id}"><option value="">Skip</option><option value="${p.id}">Requires</option>
        <option value="!${p.id}">Requires rejection</option></select>${esc(p.text)}</label>`).join('');
      return show(against?'Challenge the inference':'Add an argument',
        (against?`<p>Challenge ${key.toUpperCase()} · ${esc(nameOf(key))}</p>`:
        select('Direction','direction',{supports:'For the motion',attacks:'Against the motion'}))+
        field('Argument title','title',180)+
        `<fieldset><legend>Required premises · choose at least one</legend>${options}</fieldset>`+
        area(against?'Why does the original inference fail?':'Why do these premises justify the conclusion?','warrant')+
        area('Possible objection · optional','objection',1200,false)+
        '<small>The inference starts open for both perspectives. Assess it to see its effect.</small>',
        'Add argument',d=>submit({type:'argument',direction:against?'attacks':d.direction,
          title:d.title,target:against?key:null,warrant:d.warrant,objection:d.objection,
          premises:Object.keys(S.premises).map(k=>d[k]).filter(Boolean)},'Arguments'));
    }
    case 'review': {
      const isPremise=!!S.premises[key];
      const options={...(isPremise?{inherit:'Follow active sources'}:{}),open:'Undecided',accepted:'Accept',rejected:'Reject'};
      show(isPremise?'Assess a premise':'Assess an inference',
        `<p>${esc(nameOf(key))}</p>`+select('Fictional perspective','profile',S.profiles)+
        select('Assessment','state',options)+area('Reason for this assessment','reason',2000),
        'Record assessment',d=>submit({type:'review',target:key,...d}));
      const form=byId('edit').elements;
      const sync=()=>{form.state.value=S.reviews[form.profile.value][key]?.state || (isPremise?'inherit':'open')};
      form.profile.addEventListener('change',sync);sync();
      break;
    }
  }
}
byId('edit').addEventListener('submit',e=>{
  e.preventDefault();
  if(editing) editing(Object.fromEntries(new FormData(e.target)));
});
document.addEventListener('click',e=>{
  const target=e.target.closest('button[data-do]');
  if(!target||!S||busy)return;
  const {do:action,id}=target.dataset;
  switch(action) {
    case 'close': return modal.close();
    case 'tab': tab=id;return render();
    case 'select': return submit({type:'select',id},'Arguments');
    case 'advance':case 'demo': return submit({type:action},'Arguments');
    case 'promote': return submit({type:'promote',call:id},'Arguments');
    case 'reuse': return submit({type:'reuse',case:S.library[id].case,claim:S.library[id].claim},'Evidence');
    case 'locate': {
      tab='Evidence';
      render();
      const card=byId('premise-'+id);
      card.focus({preventScroll:true});
      card.scrollIntoView({block:'start'});
      return;
    }
    default: edit(action,id);
  }
});
fetch('/api/state').then(r=>{
  if(!r.ok)throw Error('Could not load the workspace.');
  return r.json();
}).then(data=>{S=data;render()}).catch(e=>alertUser(e.message));
