const el=id=>document.getElementById(id);
const api=async(url,body)=>{const r=await fetch(url,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});if(!r.ok)throw Error((await r.json()).detail||r.statusText);return r.json()};
const route=()=>'/api/repositories/'+el('repo').value;
function setReuseSource(id){
    el('reuse-resolutions').hidden=!id;
    el('reuse-resolutions').dataset.report=id;
    el('reuse-resolution-source').textContent=id?'Using saved resolutions from report '+id:'';
}
async function busy(fn){document.querySelector('main').inert=true;el('status').textContent='Working…';try{await fn();el('status').textContent='Ready'}catch(e){el('status').textContent=e.message}finally{document.querySelector('main').inert=false}}
async function repos(id){const rows=await api('/api/repositories');el('repo').replaceChildren(...rows.map(x=>new Option(x.name,x.id)));if(id)el('repo').value=id;if(rows.length)await historyView();else el('metrics').textContent='Import a repository to explore its history.'}
async function historyView(){
    setReuseSource('');
    const rows=await api(route()+'/history');
    for(const id of ['rev','baseline']){
        el(id).replaceChildren(...rows.map(x=>new Option(x.commit.slice(0,9)+' · '+x.message,x.commit)));
    }
    el('report').replaceChildren();
    for(const id of ['resolutions','experiment-issue','experiment-omit-sha','experiment-baseline-sha','apply-after','suite-commit','previous-revision','function-path','function-symbol'])el(id).value='';
    el('omit-merge').checked=false;
    el('preserve-merges').checked=false;
    el('risk-revision').value='';
    el('claim-revision').value='';
    await graph();
    await loadReports();
}
async function graph(){
    for(const id of ['network','detail','evidence','decision-evidence','debt-results','risk-results','claim-result'])el(id).replaceChildren();
    const g=await api(route()+'/graph?commit='+el('rev').value);
    el('metrics').textContent=g.nodes.length+' Python file'+(g.nodes.length===1?'':'s')+' · '+g.edges.length+' resolved import'+(g.edges.length===1?'':'s')+' · '+g.skipped.length+' skipped';
    if(!g.nodes.length)return;
    const nodes=new Map(g.nodes.map(n=>[n.path,n]));
    const picker=document.createElement('select');
    picker.setAttribute('aria-label','Explore file');
    for(const n of g.nodes)picker.add(new Option(n.path,n.path));
    const diagram=document.createElement('div');
    diagram.className='imports';
    el('network').append(picker,diagram);
    function focusFile(path){
        picker.value=path;
        diagram.replaceChildren();
        const links=g.edges.filter(e=>e.source===path||e.target===path);
        const incoming=links.filter(e=>e.target===path).map(e=>e.source);
        const outgoing=links.filter(e=>e.source===path).map(e=>e.target);
        for(const [label,paths] of [['Imported by',incoming],['Selected file',[path]],['Imports',outgoing]]){
            const group=document.createElement('div');
            const title=document.createElement('small');
            title.textContent=label;
            group.append(title);
            if(!paths.length)group.append('None resolved');
            for(const name of new Set(paths)){
                const node=document.createElement(name===path?'strong':'button');
                node.textContent=name;
                if(name!==path)node.onclick=()=>focusFile(name);
                group.append(node);
            }
            diagram.append(group);
        }
        const kinds={FunctionDef:'function',AsyncFunctionDef:'async function',ClassDef:'class'};
        el('detail').textContent=[
            ...links.map(e=>e.source+':'+e.line+' → '+e.target),
            ...nodes.get(path).symbols.map(s=>(kinds[s.kind]||s.kind)+' '+s.name+' · line '+s.line)
        ].join('\n');
    }
    picker.onchange=()=>focusFile(picker.value);
    focusFile(g.edges[0]?.source||g.nodes[0].path);
}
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
function renderClosureGap(gap,panel){
    if(!gap)return;
    const notice=document.createElement('p');
    notice.append(citationLink(gap.issue_url,'Issue #'+gap.issue), ' · '+gap.reason);
    const context=document.createElement('p');
    context.textContent='GitHub currently links these pull requests. Their merges are reachable at the selected revision.';
    const links=document.createElement('ul');
    for(const pr of gap.related_pull_requests){
        const item=document.createElement('li');
        item.append(citationLink(pr.url,'Related PR #'+pr.number),' · ',
            citationLink(pr.merge_commit.url,pr.merge_commit.sha.slice(0,12)));
        links.append(item);
    }
    panel.append(notice,context,links);
}
function renderEvidenceChains(answer, panel){
    const summary=document.createElement('p');
    summary.textContent=answer.answer;
    panel.append(summary);
    if(answer.trace_choices?.length){
        const choices=document.createElement('ul');
        for(const choice of answer.trace_choices){
            const item=document.createElement('li');
            const button=document.createElement('button');
            button.type='button';
            button.textContent='Trace issue #'+choice.issue+' (PR #'+choice.pull_request+')';
            button.onclick=()=>{
                el('query').value='Trace issue #'+choice.issue+' through '+choice.path+' to paired test results';
                el('ask').requestSubmit();
            };
            item.append(button);
            if(choice.subject)item.append(' · '+choice.subject);
            choices.append(item);
        }
        panel.append(choices);
    }
    for(const chain of answer.chains){
        const entry=document.createElement('details');
        entry.open=true;
        const title=document.createElement('summary');
        title.textContent=chain.classification+' · '+chain.text;
        entry.append(title);
        const steps=document.createElement('ol');
        for(const node of chain.nodes){
            const item=document.createElement('li');
            if(node.relation)item.append(node.relation+' · ');
            if(node.kind==='lineage'){
                const name=document.createElement('strong');
                name.textContent=node.symbol;
                const source=document.createElement('code');
                source.textContent=node.path+'#L'+node.line+' · '+node.commit;
                item.className='lineage-source';
                item.append(name,source);
            }else if(node.url)item.append(citationLink(node.url,node.text));
            else item.append(node.text);
            if(node.kind==='code'&&node.changes.length){
                const excerpt=document.createElement('pre');
                excerpt.textContent=node.changes.join('\n');
                item.append(excerpt,citationLink(node.diff_url,'Full commit diff'));
            }
            if(node.kind==='experiment'){
                const counts=document.createElement('p');
                const describe=(side,exit)=>side?side.tests+' cases / '+side.failures+' failures':'exit '+exit;
                counts.textContent='Baseline '+node.baseline.slice(0,12)+' · '
                    +describe(node.baseline_counts,node.baseline_exit)+'; replay '
                    +describe(node.alternative_counts,node.alternative_exit);
                item.append(counts);
                const button=document.createElement('button');
                button.textContent='Open paired report '+node.report_id.slice(0,8);
                button.onclick=()=>busy(async()=>{
                    await loadReports(node.report_id);
                    renderReport(await api(route()+'/experiments/'+node.report_id));
                    el('report').scrollIntoView();
                });
                item.append(button);
            }
            steps.append(item);
        }
        entry.append(steps);
        panel.append(entry);
    }
}
el('ask').onsubmit=event=>{
    event.preventDefault();
    if(!el('repo').value)return;
    askRepository(el('query').value);
};
function askRepository(query, offset=0){
    busy(async()=>{
        const answer=await api(route()+'/ask',{query,commit:el('rev').value,trace_offset:offset});
        const evidence=el('evidence');
        if(!offset)evidence.textContent=answer.classification+' · '+answer.retriever+(answer.notice?' · '+answer.notice:'');
        renderClosureGap(answer.closure_gap,evidence);
        if(answer.chains){
            evidence.querySelector('.trace-continuation')?.remove();
            renderEvidenceChains(answer,evidence);
            if(answer.next_trace_offset!==undefined){
                const next=document.createElement('button');
                next.type='button';
                next.className='trace-continuation';
                next.textContent='Search more changes';
                next.onclick=()=>askRepository(query,answer.next_trace_offset);
                evidence.append(next);
            }
            return;
        }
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
}
function renderClaim(claim){
    const panel=el('claim-result');
    panel.replaceChildren();
    const title=document.createElement('h3');
    title.textContent=claim.classification;
    const statement=document.createElement('p');
    statement.textContent=claim.text;
    const explanation=document.createElement('p');
    explanation.textContent=claim.explanation;
    panel.append(title,statement,explanation);
    const evidence=document.createElement('ul');
    for(const record of claim.evidence){
        const row=document.createElement('li');
        if(record.kind==='experiment'){
            row.textContent=record.text+' Baseline '+record.baseline.slice(0,12)
                +' · exit codes '+record.baseline_exit+' / '+record.alternative_exit+' ';
            const open=document.createElement('button');
            open.textContent='Open cited experiment report';
            open.onclick=()=>busy(async()=>{
                await loadReports(record.report_id);
                renderReport(await api(route()+'/experiments/'+record.report_id));
                el('report').scrollIntoView();
            });
            row.append(open);
        }else{
            const label=record.text+' · line '+record.line;
            row.append(record.url?citationLink(record.url,label):label+' · '+record.commit.slice(0,12));
        }
        evidence.append(row);
    }
    if(evidence.childNodes.length)panel.append(evidence);
}
el('claim-type').onchange=()=>{
    const paired=el('claim-type').value==='paired_outcome';
    el('claim-experiment').hidden=!paired;
    el('claim-import').hidden=paired;
};
el('verify-claim').onsubmit=event=>{
    event.preventDefault();
    if(!el('repo').value)return;
    busy(async()=>{
        const kind=el('claim-type').value;
        const claim=kind==='paired_outcome'
            ?{kind,report_id:el('claim-report').value,baseline:el('claim-baseline').value,
                alternative:el('claim-alternative').value}
            :{kind,source:el('claim-source').value.trim(),target:el('claim-target').value.trim()};
        if(Object.values(claim).some(value=>!value))throw Error('Fill in the claim evidence fields.');
        const result=await api(route()+'/ask',{
            claim,commit:el('claim-revision').value.trim()||el('rev').value
        });
        renderClaim(result.claims[0]);
    });
};
async function loadDebt(focus){
    const q=new URLSearchParams({commit:el('rev').value});
    if(focus)q.set('focus',focus);
    const result=await api(route()+'/debt?'+q);
    const panel=el('debt-results');
    panel.replaceChildren();
    const measured=document.createElement('h3');
    measured.textContent='Measured signals';
    const summary=document.createElement('p');
    summary.textContent=result.commits_examined+' first-parent commits through '+result.revision.slice(0,12)
        +' · '+result.skipped.length+' Python files skipped';
    panel.append(measured,summary);
    if(!result.modules.length)return;
    const table=document.createElement('table');
    const header=table.createTHead().insertRow();
    for(const title of ['Python file','Branch points','Churn (+/−)','Touching commits','Direct importers']){
        const th=document.createElement('th');
        th.scope='col';
        th.textContent=title;
        header.append(th);
    }
    const body=table.createTBody();
    for(const row of result.modules){
        const line=body.insertRow();
        line.insertCell().append(row.url?citationLink(row.url,row.path):row.path);
        for(const value of [row.branch_points,'+'+row.added+' / −'+row.removed,row.touches,row.direct_importers]){
            line.insertCell().textContent=value;
        }
    }
    panel.append(table);
    const label=document.createElement('label');
    label.textContent='Trace importers of ';
    const select=document.createElement('select');
    select.replaceChildren(...result.modules.map(row=>new Option(row.path,row.path)));
    select.value=result.focus;
    select.onchange=()=>busy(()=>loadDebt(select.value));
    label.append(select);
    panel.append(label);
    const selected=result.modules.find(row=>row.path===result.focus);
    if(selected.recent_changes.length){
        const evidence=document.createElement('p');
        evidence.textContent='Recent churn evidence: ';
        for(const [index,event] of selected.recent_changes.entries()){
            if(index)evidence.append(' · ');
            const name=event.commit.slice(0,12)+' (+'+event.added+'/−'+event.removed+')';
            evidence.append(event.url?citationLink(event.url,name):name);
        }
        panel.append(evidence);
    }
    const inferred=document.createElement('h3');
    inferred.textContent='Inferred impact';
    const note=document.createElement('p');
    note.textContent=result.inferred_impact.length+' reachable importers within '+result.impact_hop_limit
        +' hops. Paths indicate potential exposure to changes.';
    panel.append(inferred,note);
    const list=document.createElement('ul');
    for(const impact of result.inferred_impact){
        const item=document.createElement('li');
        item.append(impact.path+' · '+impact.hops+' hop'+(impact.hops===1?'':'s')+' · ');
        for(const [index,edge] of impact.chain.entries()){
            if(index)item.append(' → ');
            const name=edge.source+':'+edge.line;
            item.append(edge.url?citationLink(edge.url,name):name);
        }
        item.append(' → '+result.focus);
        list.append(item);
    }
    panel.append(list);
}
el('analyze-debt').onclick=()=>{
    if(el('repo').value)busy(()=>loadDebt());
};
function renderRisk(result){
    const panel=el('risk-results');
    panel.replaceChildren();
    const summary=document.createElement('p');
    summary.textContent='Heuristic score out of 100 · '+result.churn_commits+' churn commits · '
        +result.defect_commits+' commits scanned for defect hints · '+result.indexed_test_files+' indexed test files';
    panel.append(summary);
    if(result.skipped.length){
        const skipped=document.createElement('p');
        skipped.textContent=result.skipped.length+' Python files were skipped during parsing.';
        panel.append(skipped);
    }
    for(const run of result.test_runs){
        const test=document.createElement('p');
        const button=document.createElement('button');
        button.textContent='Saved baseline pytest: '+run.counts.tests+' cases, '+run.counts.failures
            +' failures, '+run.counts.errors+' errors, '+run.counts.skipped+' skipped';
        button.onclick=()=>busy(async()=>{
            await loadReports(run.report_id);
            renderReport(await api(route()+'/experiments/'+run.report_id));
            el('report').scrollIntoView();
        });
        test.append(button);
        panel.append(test);
    }
    if(!result.test_runs.length){
        const test=document.createElement('p');
        test.textContent='No saved pytest run with this revision as both source and suite.';
        panel.append(test);
    }
    const note=document.createElement('p');
    note.textContent='Commit subjects suggest possible fixes. Test imports indicate static links. Both are proxies.';
    panel.append(note);
    for(const module of result.modules){
        const details=document.createElement('details');
        const title=document.createElement('summary');
        title.textContent=module.path+' · '+module.score+'/100';
        details.append(title);
        if(module.url)details.append(citationLink(module.url,'View source at selected revision'));
        const list=document.createElement('ul');
        for(const driver of module.drivers){
            const li=document.createElement('li');
            li.textContent=driver.label+': '+(driver.value===null?'Unavailable':driver.value
                +' · '+driver.points+' of '+driver.weight+' points'+(driver.cap?' (cap '+driver.cap+')':''));
            const sources=document.createElement('ul');
            for(const event of driver.evidence){
                const item=document.createElement('li');
                const label=event.commit?event.commit.slice(0,12)+(event.subject?' · '+event.subject
                    :' (+'+event.added+'/−'+event.removed+')'):event.path+':'+event.line;
                item.append(event.url?citationLink(event.url,label):label);
                sources.append(item);
            }
            if(sources.childNodes.length)li.append(sources);
            list.append(li);
        }
        details.append(list);
        panel.append(details);
    }
}
el('analyze-risk').onclick=()=>{
    if(el('repo').value){
        const q=new URLSearchParams({commit:el('risk-revision').value.trim()||el('rev').value});
        busy(async()=>renderRisk(await api(route()+'/risk?'+q)));
    }
};
function renderDecision(result){
    const panel=el('decision-evidence');
    panel.replaceChildren();
    const heading=document.createElement('h3');
    heading.textContent=result.issue_description?.title||'Issue #'+result.issue;
    const status=document.createElement('p');
    status.textContent=result.status+' · Revision '+result.revision.slice(0,12);
    panel.append(heading,status);
    if(!result.chain){
        const reason=document.createElement('p');
        reason.textContent=result.reason;
        panel.append(reason);
        renderClosureGap(result.closure_gap,panel);
        return;
    }
    const chain=document.createElement('p');
    const closure=result.chain.closing_pull_request;
    chain.append(citationLink(result.chain.url,'Issue #'+result.issue),' → ',
        citationLink(closure.url,'PR #'+closure.number),' → ',
        citationLink(result.decision.url,'Merge '+result.decision.commit.slice(0,12)));
    panel.append(chain);
    for(const [label,description] of [
        ['Recorded proposal and rationale',result.issue_description],
        ['Recorded implementation',result.pr_description]
    ]){
        const title=document.createElement('h4');
        title.textContent=label;
        panel.append(title);
        if(!description?.excerpts.length){
            const missing=document.createElement('p');
            missing.textContent='No description excerpt is available at this revision.';
            panel.append(missing);
            continue;
        }
        const excerpts=document.createElement('blockquote');
        excerpts.textContent=description.excerpts.join('\n\n');
        panel.append(excerpts,citationLink(description.url,'Open source'));
    }
    const files=document.createElement('h4');
    files.textContent='Changed paths ('+result.file_count+')';
    const list=document.createElement('ul');
    for(const file of result.files){
        const li=document.createElement('li');
        li.append(file.selected_url?citationLink(file.selected_url,file.path):file.path,
            file.selected_state==='matches_merge'?' · Matches merge at selected revision':' · Differs from merge at selected revision');
        if(file.merge_url)li.append(' · ',citationLink(file.merge_url,'View at merge'));
        list.append(li);
    }
    panel.append(files,list);
    if(result.experiments.length){
        const title=document.createElement('h4');
        title.textContent='Related counterfactual reports';
        panel.append(title);
        for(const experiment of result.experiments){
            const button=document.createElement('button');
            button.textContent=experiment.mode+' · baseline '+experiment.baseline.slice(0,12);
            button.onclick=()=>busy(async()=>{
                await loadReports(experiment.id);
                renderReport(await api(route()+'/experiments/'+experiment.id));
                el('report').scrollIntoView();
            });
            panel.append(button);
        }
    }
}
el('decision-form').onsubmit=event=>{
    event.preventDefault();
    if(!el('repo').value)return;
    busy(async()=>renderDecision(await api(
        route()+'/decisions/'+el('decision-issue').value+'?commit='+el('rev').value
    )));
};
async function loadReports(selected=''){
    const rows=await api(route()+'/experiments');
    const options=rows.map(row=>new Option(
        new Date(row.created_at).toLocaleString()+' · '+row.mode+' · '+row.status,row.id
    ));
    el('saved-reports').replaceChildren(new Option('Select a report',''),...options);
    el('saved-reports').value=selected;
    const claimReport=el('claim-report');
    const previous=claimReport.value;
    claimReport.replaceChildren(new Option('Select a saved report',''),...rows
        .filter(row=>row.mode==='pytest'||row.mode==='unittest')
        .map(row=>new Option(new Date(row.created_at).toLocaleString()+' · '+row.mode+' · '+row.id.slice(0,8),row.id)));
    if([...claimReport.options].some(option=>option.value===previous))claimReport.value=previous;
}
function conflictBlocks(draft){
    const markers=/^(<{7,}|\|{7,}|={7,}|>{7,})(?:[ \t][^\n]*)?(?:\n|$)/gm;
    const blocks=[];
    let block;
    for(const marker of draft.matchAll(markers)){
        const [,line]=marker;
        const end=marker.index+marker[0].length;
        if(line[0]==='<'){
            if(block)return [];
            block={start:marker.index,replayStart:end,width:line.length};
        }else if(block && line.length===block.width){
            if(line[0]==='|' && block.replayEnd===undefined){
                block.replayEnd=marker.index;
                block.baseStart=end;
            }else if(line[0]==='=' && block.incomingStart===undefined){
                block.replayEnd??=marker.index;
                if(block.baseStart!==undefined)block.base=draft.slice(block.baseStart,marker.index);
                block.incomingStart=end;
            }else if(line[0]==='>' && block.incomingStart!==undefined){
                blocks.push({
                    start:block.start,end,
                    replay:draft.slice(block.replayStart,block.replayEnd),
                    base:block.base,
                    incoming:draft.slice(block.incomingStart,marker.index),
                });
                block=undefined;
            }else{
                return [];
            }
        }
    }
    return block ? [] : blocks;
}
const replaySides={replay:'Replay',base:'Common base',incoming:'Incoming'};
const transferSides={replay:'Rebuilt merge',base:'Automatic base',incoming:'Recorded merge'};
function conflictEditor(file, form, sideLabels){
    const group=document.createElement('fieldset');
    group.className='conflict-file';
    const legend=document.createElement('legend');
    legend.textContent=file.path;
    group.append(legend);
    form.append(group);
    const draft=file.draft.replaceAll('\r\n','\n');
    const blocks=conflictBlocks(draft);
    const full=document.createElement('textarea');
    full.rows=14;
    full.wrap='off';
    full.spellcheck=false;
    full.setAttribute('aria-label','Full file '+file.path);
    if(file.allow_delete){
        const context=document.createElement('p');
        context.textContent=file.deleted_side==='rebuilt'
            ?'The rebuilt merge deleted this file. The editor shows the recorded version.'
            :'The recorded merge deleted this file. The editor shows the rebuilt version.';
        const label=document.createElement('label');
        label.textContent='Resolution for '+file.path;
        const action=document.createElement('select');
        action.setAttribute('aria-label',label.textContent);
        action.required=true;
        action.append(new Option('Choose a resolution',''),new Option('Keep or edit file','full_file'),
            new Option('Delete file','delete'));
        label.append(action);
        full.value=draft;
        full.readOnly=true;
        action.onchange=()=>{full.readOnly=action.value!=='full_file'};
        group.append(context,label,full);
        return ()=>({text:action.value==='delete'?null:full.value,choices:action.value});
    }
    if(!blocks.length){
        full.value=draft;
        const help=document.createElement('p');
        help.textContent='Edit the complete file and remove any Git conflict markers before retrying.';
        group.append(help,full);
        return ()=>({text:full.value,choices:'full_file'});
    }
    const cards=document.createElement('div');
    const choices=blocks.map((block,index)=>{
        const card=document.createElement('fieldset');
        const heading=document.createElement('legend');
        heading.textContent='Block '+(index+1)+' · line '+draft.slice(0,block.start).split('\n').length;
        const sides=document.createElement('div');
        sides.className='conflict-sides';
        const label=document.createElement('label');
        label.textContent='Resolution for block '+(index+1);
        const edit=document.createElement('textarea');
        edit.rows=6;
        edit.spellcheck=false;
        label.append(edit);
        const status=document.createElement('p');
        status.textContent='Choose a side or enter your own resolution.';
        let choice;
        const mark=(value,message)=>{choice=value;status.textContent=message};
        for(const [key,name] of Object.entries(sideLabels)){
            const content=block[key];
            const side=document.createElement('div');
            const title=document.createElement('h5');
            title.textContent=name;
            const code=document.createElement('pre');
            code.textContent=content===undefined?'Unavailable in this saved draft.':content||'(empty)';
            const select=document.createElement('button');
            select.type='button';
            select.textContent='Use '+name.toLowerCase();
            select.disabled=content===undefined;
            select.onclick=()=>{edit.value=content;mark(key,name+' selected')};
            side.append(title,code,select);
            sides.append(side);
        }
        const empty=document.createElement('button');
        empty.type='button';
        empty.textContent='Remove block content';
        empty.onclick=()=>{edit.value='';mark('empty','Empty resolution selected')};
        edit.oninput=()=>mark('custom','Custom resolution');
        card.append(heading,sides,label,empty,status);
        cards.append(card);
        return {edit,choice:()=>choice};
    });
    const compose=requireAll=>{
        let cursor=0;
        let result='';
        for(const [index,block] of blocks.entries()){
            const choice=choices[index];
            if(requireAll && !choice.choice()){
                choice.edit.focus();
                throw Error('Resolve block '+(index+1)+' in '+file.path+'.');
            }
            const content=choice.edit.value;
            const terminator=content && !content.endsWith('\n') && block.end<draft.length?'\n':'';
            result+=draft.slice(cursor,block.start)+(choice.choice()?content+terminator:draft.slice(block.start,block.end));
            cursor=block.end;
        }
        return result+draft.slice(cursor);
    };
    const advanced=document.createElement('button');
    advanced.type='button';
    advanced.textContent='Edit full file';
    full.hidden=true;
    advanced.onclick=()=>{
        full.value=compose(false);
        cards.hidden=true;
        advanced.hidden=true;
        full.hidden=false;
        full.focus();
    };
    group.append(cards,advanced,full);
    return ()=>full.hidden
        ? {text:compose(true),choices:choices.map(item=>item.choice())}
        : {text:full.value,choices:'full_file'};
}
function renderConflictDiff(result,panel,label,baseLabel='original baseline'){
    const title=document.createElement('h4');
    title.textContent=label+' against '+baseLabel+' '+result.baseline.slice(0,12);
    panel.replaceChildren(title);
    for(const file of result.files){
        const heading=document.createElement('h5');
        heading.textContent=file.path;
        if(file.old_mode && file.old_mode!==file.new_mode){
            heading.textContent+=' · '+file.old_mode+' → '+file.new_mode;
        }
        const diff=document.createElement('pre');
        diff.textContent=file.reason || file.diff || (file.truncated?'Diff truncated.':'No text changes.');
        panel.append(heading,diff);
        if(file.truncated && file.diff){
            const notice=document.createElement('p');
            notice.textContent='Diff truncated.';
            panel.append(notice);
        }
    }
    if(result.omitted_files){
        const notice=document.createElement('p');
        notice.textContent='Files beyond the diff limit · '+result.omitted_files;
        panel.append(notice);
    }
    if(!result.files.length)panel.append('No changed files.');
}
function renderConflict(report, panel){
    const heading=document.createElement('h4');
    heading.textContent='Resolve replay conflict';
    const context=document.createElement('p');
    context.textContent='Replay stopped at '+report.failed.slice(0,12)+' · '+report.paths.join(', ');
    panel.append(heading,context);
    if(!report.can_retry){
        const help=document.createElement('p');
        help.textContent='A guided text draft is unavailable for this attempt. Use Conflict resolutions under Merge and conflict options.';
        panel.append(help);
        return;
    }
    const help=document.createElement('p');
    help.textContent='Compare the replay, common base, and incoming change. Resolve each block and preview the diff against the original baseline before retrying.';
    panel.append(help,conflictForm(report.id,report.conflict_files,false));
}
function conflictForm(reportId,files,transfer){
    const form=document.createElement('form');
    form.className='conflict-editor';
    const labels=transfer?transferSides:replaySides;
    const editors=files.map(file=>[file,conflictEditor(file,form,labels)]);
    const error=document.createElement('div');
    error.setAttribute('role','alert');
    const request=(action,onSuccess)=>{
        error.textContent='';
        let resolutions;
        try{
            resolutions=editors.map(([file,read])=>{
                const {text,choices}=read();
                const crlf=text!==null && file.draft.includes('\r\n');
                return [file.path,crlf?text.replaceAll('\n','\r\n'):text,choices];
            });
        }catch(failure){
            error.textContent=failure.message;
            return;
        }
        busy(async()=>{
            try{
                const body={files:Object.fromEntries(resolutions.map(([path,text])=>[path,text]))};
                if(action!=='preview')body.choices=Object.fromEntries(resolutions.map(([path,,choices])=>[path,choices]));
                const result=await api(route()+'/experiments/'+reportId+'/'+action,body);
                await onSuccess(result);
            }catch(failure){
                error.textContent=failure.message;
                throw failure;
            }
        });
    };
    if(!transfer){
        const preview=document.createElement('button');
        preview.type='button';
        preview.textContent='Preview resolved diff';
        const previewPanel=document.createElement('div');
        previewPanel.className='conflict-preview';
        previewPanel.setAttribute('aria-live','polite');
        form.oninput=()=>previewPanel.replaceChildren();
        form.onclick=event=>{
            if(event.target.closest('.conflict-file button'))previewPanel.replaceChildren();
        };
        preview.onclick=()=>request('preview',result=>renderConflictDiff(result,previewPanel,'Resolved diff preview'));
        form.append(preview,previewPanel);
    }
    const submit=document.createElement('button');
    submit.textContent=transfer?'Review resolved merge edits':'Apply resolutions and retry';
    form.append(submit,error);
    form.onsubmit=event=>{
        event.preventDefault();
        request(transfer?'resolve-merge-edits':'resolve',result=>openExperiment(result.report_id));
    };
    return form;
}
async function openExperiment(id){
    await loadReports(id);
    renderReport(await api(route()+'/experiments/'+id));
}
function mergeHistory(report){
    const details=document.createElement('details');
    const summary=document.createElement('summary');
    const content=document.createElement('div');
    summary.textContent='Merge history';
    content.setAttribute('aria-live','polite');
    details.append(summary,content);
    const url=route()+'/experiments/'+report.id+'/history';
    let loaded=false;
    details.ontoggle=async()=>{
        if(!details.open||loaded)return;
        loaded=true;
        content.textContent='Loading merge history…';
        try{
            const history=await api(url);
            const description=document.createElement('p');
            description.textContent='Original Git parent links. A side-branch commit linked to a replayed merge contributes to that merge’s ancestry. The replay applied the merge’s first-parent change as one step.';
            const list=document.createElement('ul');
            if(report.replay_mode==='preserve_merges'){
                description.textContent='Follow original Git links below. Each rebuilt commit lists its new parents in Git order. Unaffected branches keep their original IDs.';
            }
            list.className='merge-history';
            const visible=new Set(history.nodes.map(node=>node.commit));
            function commitLink(sha){
                const text=sha.slice(0,12);
                if(!visible.has(sha))return text+(sha===history.base?' (replay base)':' (outside view)');
                const link=document.createElement('a');
                link.href='#merge-history-'+sha;
                link.textContent=text;
                link.title=sha;
                return link;
            }
            const labels={replayed:'Replayed directly',omitted:'Omitted',stopped:'Replay stopped here',original_only:'Original history'};
            for(const node of history.nodes){
                const item=document.createElement('li');
                item.id='merge-history-'+node.commit;
                item.tabIndex=-1;
                const heading=document.createElement('strong');
                heading.textContent=node.commit.slice(0,12)+' · '+labels[node.replay_status]+' · '+node.subject;
                heading.title=node.commit;
                item.append(heading);
                if(node.alternative_parents){
                    const rebuilt=document.createElement('div');
                    rebuilt.textContent='Rebuilt '+node.alternative.slice(0,12)+' · Parents '+node.alternative_parents.map(id=>id.slice(0,12)).join(' + ');
                    rebuilt.title=[node.alternative,...node.alternative_parents].join(' ');
                    item.append(rebuilt);
                }
                node.parents.forEach((parent,index)=>{
                    const edge=document.createElement('div');
                    edge.append((index===0?'First parent: ':'Merge parent: '),commitLink(parent));
                    item.append(edge);
                });
                for(const merge of node.introduced_by_replayed_merges){
                    const edge=document.createElement('div');
                    edge.append('Original side-branch ancestry of replayed merge: ',commitLink(merge));
                    item.append(edge);
                }
                list.append(item);
            }
            content.replaceChildren(description,list);
            if(history.truncated||history.ancestry_truncated){
                const limit=document.createElement('p');
                limit.textContent='This view is limited to 80 commits in the original history and 80 side-branch commits per replayed merge.';
                content.append(limit);
            }
        }catch(error){
            content.textContent='Could not load merge history. Close and reopen to retry. '+error.message;
            loaded=false;
        }
    };
    return details;
}

function resolutionList(steps,sideLabels){
    const labels={...sideLabels,empty:'Removed block content',custom:'Custom resolution',
        full_file:'Full-file edit',delete:'Deleted file',unrecorded:'Choice unavailable'};
    const list=document.createElement('ul');
    for(const step of steps){
        for(const file of step.files){
            const item=document.createElement('li');
            const choices=file.blocks?.map(block=>'Block '+block.block+' · '+labels[block.choice]).join(', ');
            const revision=step.commit?' @ '+step.commit.slice(0,12):'';
            item.textContent=file.path+revision+' · '+(choices||labels[file.mode]);
            list.append(item);
        }
    }
    return list;
}
function mergeReview(review,source,approved){
    const section=document.createElement('details');
    section.className='conflict-preview';
    section.open=!approved;
    const summary=document.createElement('summary');
    summary.textContent=(approved?'Applied merge edits':'Review merge edits')+' · '+review.commit.slice(0,12);
    section.append(summary);
    if(review.matched_conflicts){
        const description=document.createElement('p');
        description.textContent='The original and rebuilt merges have matching conflicts. The base and both parent files match byte for byte. Review how the recorded commit resolved each conflict.';
        const list=document.createElement('ul');
        for(const match of review.matched_conflicts){
            const row=document.createElement('li');
            row.textContent=match.path+' · Base '+match.base_blob.slice(0,12)+' · First parent '+match.rebuilt_blob.slice(0,12)+' · Second parent '+match.incoming_blob.slice(0,12);
            list.append(row);
        }
        section.append(description,list);
    }
    const historical=document.createElement('div');
    renderConflictDiff(review.historical_diff,historical,'Recorded merge',review.matched_conflicts?'original conflict draft':'automatic merge');
    section.append(historical);
    if(review.can_resolve && !approved){
        const heading=document.createElement('h4');
        heading.textContent='Resolve historical merge edits';
        const help=document.createElement('p');
        help.textContent='The recorded edits conflict with the rebuilt merge. Resolve each file, then review the proposed changes before retrying the replay.';
        section.append(heading,help,conflictForm(source,review.conflict_files,true));
        return section;
    }
    if(review.resolution){
        const heading=document.createElement('h4');
        heading.textContent='Historical merge resolutions';
        const reopen=document.createElement('button');
        reopen.textContent='Reopen original conflict';
        reopen.onclick=()=>busy(()=>openExperiment(review.resolution.conflict_report));
        section.append(heading,resolutionList([review.resolution],transferSides),reopen);
    }
    if(review.proposed_diff){
        const proposed=document.createElement('div');
        renderConflictDiff(review.proposed_diff,proposed,'Proposed changes',review.matched_conflicts?'rebuilt conflict draft':'rebuilt merge');
        section.append(proposed);
    }
    const note=document.createElement('p');
    section.append(note);
    if(approved){
        note.textContent='Approved in report '+source;
    }else if(review.can_apply){
        note.textContent='Applying these changes starts a new replay with the saved test settings.';
        const apply=document.createElement('button');
        apply.textContent='Apply merge edits and retry';
        apply.onclick=()=>busy(async()=>{
            const result=await api(route()+'/experiments/'+source+'/apply-merge-edits',{});
            await openExperiment(result.report_id);
        });
        section.append(apply);
    }else{
        note.textContent=review.reason+(review.paths?.length?' · '+review.paths.join(', '):'');
    }
    return section;
}

function renderReport(report){
    const panel=el('report');
    panel.replaceChildren();
    const heading=document.createElement('h3');
    heading.textContent=report.status+' · '+report.mode;
    const provenance=document.createElement('p');
    provenance.textContent='Baseline '+report.baseline.slice(0,12)+(report.function
        ?' · Retained '+report.function.symbol+' from '+report.function.previous.commit.slice(0,12)
        :report.intervention==='apply_earlier'
        ?' · Fix '+report.fix.slice(0,12)+' applied after '+report.apply_after.slice(0,12)
        :report.decision?' · Reversed decision '+report.decision.commit.slice(0,12)
        :' · Omitted '+report.omitted.slice(0,12));
    panel.append(heading,provenance);
    if(report.reuse_resolutions_from){
        const reuse=document.createElement('p');
        const count=report.replay.filter(step=>step.reused_resolution).length;
        reuse.textContent='Source report '+report.reuse_resolutions_from+' · Reused resolutions at '+count+' replay steps';
        panel.append(reuse);
        if(report.reuse_mismatch){
            const notice=document.createElement('p');
            notice.textContent='The saved resolution did not match the new conflict. Review the current draft.';
            panel.append(notice);
        }
    }
    if(report.reuse_settings){
        const reuse=document.createElement('button');
        reuse.textContent='Use saved resolutions in new replay';
        reuse.onclick=()=>{
            const settings=report.reuse_settings;
            el('intervention').value=settings.revert_decision?'revert':settings.apply_after?'earlier':'omit';
            el('intervention').onchange();
            el('experiment-omit-sha').value=settings.revert_decision || settings.omit;
            el('experiment-baseline-sha').value=settings.baseline;
            el('apply-after').value=settings.apply_after || '';
            el('suite-commit').value=settings.suite_commit || '';
            el('runner').value=settings.runner || (settings.tests?'unittest':'');
            el('experiment-issue').value=settings.issue || '';
            el('omit-merge').checked=settings.omit_merge;
            el('preserve-merges').checked=Boolean(settings.preserve_merges);
            el('resolutions').value='';
            setReuseSource(report.id);
            el('run').focus();
        };
        panel.append(reuse);
    }
    if(report.reason){
        const reason=document.createElement('p');
        reason.textContent=report.reason+' · '+report.failed.slice(0,12);
        panel.append(reason);
    }
    if(report.replay_mode==='first_parent'||report.replay_mode==='preserve_merges'){
        const replay=document.createElement('p');
        replay.textContent='First-parent replay · '+report.replay.length+' downstream commits applied';
        if(report.replay_mode==='preserve_merges'){
            const joins=report.replay.filter(step=>step.alternative_parents.length===2).length;
            replay.textContent='Branch replay · '+report.replay.length+' commits rebuilt · '+joins+' two-parent merges';
        }
        panel.append(replay,mergeHistory(report));
    }
    if(report.decision?.subject){
        const decision=document.createElement('p');
        decision.textContent=report.decision.subject;
        panel.append(decision);
    }
    if(report.function){
        const sources=document.createElement('p');
        const {baseline,previous,path}=report.function;
        sources.append(path+' · ');
        for(const [label,source] of [['Baseline definition',baseline],['Earlier definition',previous]]){
            const text=label+' (line '+source.line+')';
            if(label==='Earlier definition')sources.append(' · ');
            sources.append(source.url?citationLink(source.url,text):text);
        }
        panel.append(sources);
    }
    if(report.citation){
        const evidence=document.createElement('p');
        const {citation}=report;
        const closure=citation.closing_pull_request;
        evidence.append(citationLink(citation.url,'Issue #'+citation.number),' · ',
            citationLink(closure.url,'PR #'+closure.number),' · ',
            citationLink(closure.merge_commit.url,closure.merge_commit.sha.slice(0,12)));
        panel.append(evidence);
    }
    const tests=report.tests;
    if(tests.baseline?.counts || tests.alternative?.counts){
        const table=document.createElement('table');
        const header=table.createTHead().insertRow();
        const showCoverage=Boolean(tests.baseline?.line_coverage||tests.alternative?.line_coverage);
        const columns=['Snapshot','Passed','Failed','Errors','Skipped','Exit','Wall time'];
        if(showCoverage)columns.push('Line coverage (src/)');
        for(const label of columns){
            const cell=document.createElement('th');
            cell.scope='col';
            cell.textContent=label;
            header.append(cell);
        }
        const body=table.createTBody();
        for(const [key,label] of [['baseline','Original'],['alternative','Replay']]){
            const side=tests[key]||{};
            const c=side.counts;
            const row=body.insertRow();
            const values=c?[label,+c.tests-c.failures-c.errors-c.skipped,c.failures,c.errors,
                c.skipped,side.exit_code,side.wall_seconds+' s']:
                [label,side.status||'Unavailable','—','—','—','—','—'];
            if(showCoverage){
                const coverage=side.line_coverage;
                values.push(coverage?((100*coverage.covered/coverage.statements).toFixed(1)
                    +'% ('+coverage.covered+'/'+coverage.statements+')'):'—');
            }
            for(const value of values)row.insertCell().textContent=value;
        }
        panel.append(table);
    }else if(tests.baseline && tests.alternative){
        const table=document.createElement('table');
        const header=table.createTHead().insertRow();
        for(const title of ['Snapshot','Test outcome','Exit','Wall time']){
            const th=document.createElement('th');
            th.scope='col';
            th.textContent=title;
            header.append(th);
        }
        const body=table.createTBody();
        for(const [name,side] of [['Original',tests.baseline],['Replay',tests.alternative]]){
            const row=body.insertRow();
            const time=side.seconds??side.wall_seconds;
            for(const value of [name,side.status,side.exit_code??'—',time==null?'—':time+' s']){
                row.insertCell().textContent=value;
            }
        }
        panel.append(table);
    }else{
        const state=document.createElement('p');
        state.textContent='Tests: '+tests.status+(tests.reason?' · '+tests.reason:'');
        panel.append(state);
    }
    if(report.conflict_resolutions?.length){
        const heading=document.createElement('h4');
        heading.textContent='Recorded conflict resolutions';
        panel.append(heading,resolutionList(report.conflict_resolutions,replaySides));
    }
    for(const approval of report.approved_merges||[]){
        panel.append(mergeReview(approval.review,approval.report_id,true));
    }
    if(report.merge_review)panel.append(mergeReview(report.merge_review,report.id,false));
    if(report.final_diff){
        const diff=document.createElement('details');
        diff.className='conflict-preview';
        const summary=document.createElement('summary');
        summary.textContent='Final diff';
        const content=document.createElement('div');
        renderConflictDiff(report.final_diff,content,'Final diff');
        diff.append(summary,content);
        panel.append(diff);
    }
    if(report.status==='Conflict' && report.paths?.length)renderConflict(report,panel);
    const download=document.createElement('a');
    download.href=route()+'/experiments/'+report.id;
    download.download='codedna-experiment-'+report.id+'.json';
    download.textContent='Download JSON report';
    panel.append(download);
    const details=document.createElement('details');
    const summary=document.createElement('summary');
    summary.textContent='Structured report and test details';
    const json=document.createElement('pre');
    json.textContent=JSON.stringify(report,null,2);
    details.append(summary,json);
    panel.append(details);
}
el('saved-reports').onchange=()=>{
    const id=el('saved-reports').value;
    if(id)busy(async()=>renderReport(await api(route()+'/experiments/'+id)));
    else el('report').replaceChildren();
};
el('clear-reuse').onclick=()=>setReuseSource('');
el('run').onclick=()=>{
    if(!el('repo').value)return;
    busy(async()=>{
        const query={baseline:el('experiment-baseline-sha').value.trim()||el('baseline').value,
            runner:el('runner').value||null};
        if(el('intervention').value==='retain'){
            query.retain={revision:el('previous-revision').value.trim(),
                path:el('function-path').value.trim(),symbol:el('function-symbol').value.trim()};
            if(Object.values(query.retain).some(value=>!value))throw Error('Enter the earlier revision, Python file, and function name.');
        }else{
            const selected=el('experiment-omit-sha').value.trim()||el('rev').value;
            if(el('intervention').value==='revert')query.revert_decision=selected;
            else query.omit=selected;
            query.omit_merge=el('omit-merge').checked;
            query.preserve_merges=el('preserve-merges').checked;
            if(el('experiment-issue').value)query.issue=Number(el('experiment-issue').value);
            if(el('resolutions').value.trim())query.resolutions=JSON.parse(el('resolutions').value);
            if(el('reuse-resolutions').dataset.report)query.reuse_resolutions_from=el('reuse-resolutions').dataset.report;
        }
        if(el('intervention').value==='earlier'){
            query.apply_after=el('apply-after').value.trim();
            if(!query.apply_after)throw Error('Enter the commit SHA to apply the fix after.');
        }
        if(el('suite-commit').value.trim())query.suite_commit=el('suite-commit').value.trim();
        const result=await api(route()+'/experiments',query);
        await loadReports(result.report_id);
        renderReport(await api(route()+'/experiments/'+result.report_id));
    });
};
el('omit-merge').onchange=()=>{
    if(el('omit-merge').checked)el('preserve-merges').checked=false;
};
el('preserve-merges').onchange=()=>{
    if(el('preserve-merges').checked)el('omit-merge').checked=false;
};
el('intervention').onchange=()=>{
    el('preserve-field').hidden=el('intervention').value!=='omit';
    if(el('preserve-field').hidden)el('preserve-merges').checked=false;
    el('apply-after-field').hidden=el('intervention').value!=='earlier';
    el('retain-fields').hidden=el('intervention').value!=='retain';
    if(el('intervention').value==='retain')setReuseSource('');
};
busy(repos);
