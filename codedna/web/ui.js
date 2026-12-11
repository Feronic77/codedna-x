const el=id=>document.getElementById(id);
const api=async(url,body)=>{const r=await fetch(url,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});if(!r.ok)throw Error((await r.json()).detail||r.statusText);return r.json()};
const route=()=>'/api/repositories/'+el('repo').value;
async function busy(fn){document.querySelector('main').inert=true;el('status').textContent='Working…';try{await fn();el('status').textContent='Ready'}catch(e){el('status').textContent=e.message}finally{document.querySelector('main').inert=false}}
async function repos(id){const rows=await api('/api/repositories');el('repo').replaceChildren(...rows.map(x=>new Option(x.name,x.id)));if(id)el('repo').value=id;if(rows.length)await historyView();else el('metrics').textContent='Import a repository to explore its history.'}
async function historyView(){const rows=await api(route()+'/history');el('rev').replaceChildren(...rows.map(x=>new Option(x.commit.slice(0,9)+' · '+x.message,x.commit)));await graph()}
async function graph(){for(const id of ['network','detail','report','evidence'])el(id).replaceChildren();const g=await api(route()+'/graph?commit='+el('rev').value);el('metrics').textContent=g.nodes.length+' Python files · '+g.edges.length+' resolved imports · '+g.skipped.length+' skipped';for(const n of g.nodes){const b=document.createElement('button');b.textContent=n.path;b.onclick=()=>{el('detail').textContent=[n.path,...g.edges.filter(e=>e.source===n.path||e.target===n.path).map(e=>e.source+':'+e.line+' → '+e.target),...n.symbols.map(s=>s.kind+' '+s.name+' · line '+s.line)].join('\n')};el('network').append(b)}}
el('importer').onsubmit=e=>{e.preventDefault();busy(async()=>repos((await api('/api/repositories',{source:el('source').value.trim()})).id))};
el('repo').onchange=()=>busy(historyView);el('rev').onchange=()=>busy(graph);
function citationLink(url,text){
    const link=document.createElement('a');
    link.href=url;
    link.target='_blank';
    link.rel='noopener noreferrer';
    link.textContent=text;
    return link;
}
el('ask').onsubmit=event=>{
    event.preventDefault();
    if(!el('repo').value)return;
    busy(async()=>{
        const answer=await api(route()+'/ask',{query:el('query').value,commit:el('rev').value});
        const evidence=el('evidence');
        evidence.textContent=answer.classification+' · '+answer.retriever+(answer.notice?' · '+answer.notice:'');
        for(const hit of answer.evidence){
            const item=document.createElement('section');
            const heading=document.createElement('p');
            if(hit.url){
                heading.append(citationLink(hit.url,hit.text));
            }else{
                heading.textContent=hit.text+' · '+hit.commit.slice(0,12)+(hit.line?' · line '+hit.line:'');
            }
            item.append(heading);
            if(hit.body_excerpt){
                const excerpt=document.createElement('blockquote');
                excerpt.textContent=hit.body_excerpt.text;
                const source=document.createElement('p');
                source.append(citationLink(hit.body_excerpt.url,'GitHub description'));
                item.append(excerpt,source);
            }
            if(hit.merge_commit){
                const merge=document.createElement('p');
                merge.append('Merge result ',citationLink(hit.merge_commit.url,hit.merge_commit.sha.slice(0,12)));
                item.append(merge);
            }
            if(hit.closing_pull_request){
                const closure=hit.closing_pull_request;
                const chain=document.createElement('p');
                chain.append('Closed by ',citationLink(closure.url,'PR #'+closure.number),
                    ' · Merge result ',citationLink(closure.merge_commit.url,closure.merge_commit.sha.slice(0,12)));
                item.append(chain);
            }
            evidence.append(item);
        }
    });
};
el('run').onclick=()=>{if(el('repo').value)busy(async()=>{const r=await api(route()+'/experiments',{omit:el('rev').value,tests:el('tests').checked});el('report').textContent=JSON.stringify(r,null,2)})};busy(repos);
