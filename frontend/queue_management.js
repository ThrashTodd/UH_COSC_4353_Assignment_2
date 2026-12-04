(() => {
 const BASE='http://127.0.0.1:8000', $=id=>document.getElementById(id);
 let services=[], current=null;
 async function api(path,options={}) {
  const r=await fetch(BASE+path,{...options,headers:{'Content-Type':'application/json',...(options.headers||{})}});
  const data=r.status===204?null:await r.json();
  if(!r.ok)throw new Error(typeof data?.detail==='string'?data.detail:'Request failed');
  return data;
 } 

 function message(s){$('queueMessage').textContent=s;$('queueMessage').classList.remove('hidden');}
 const escape=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 async function loadServices(){
   services=await api('/services');
   const wanted=new URLSearchParams(location.search).get('service');
   const selection=$('queueServiceSelect'),prev=selection.value||wanted;
   selection.replaceChildren();
   for(const svc of services){const o=document.createElement('option');o.value=svc.id;o.textContent=svc.name;selection.append(o);}
   if(services.some(s=>s.id===prev))selection.value=prev;
 }

 async function refresh(){
   const sid=$('queueServiceSelect').value;if(!sid)return;
   current=await api('/queues/'+encodeURIComponent(sid));
   $('selectedServiceStat').textContent=current.service_name;
   $('selectedQueueLengthStat').textContent=current.waiting_count;
   $('selectedDurationStat').textContent=current.duration+' min';
   $('selectedQueueStatusStat').textContent=current.isOpen?'Open':'Closed';
   $('queueListTitle').textContent=current.service_name+' Queue';
   $('toggleSelectedQueueBtn').textContent=current.isOpen?'Close Queue':'Open Queue';
	const serving = current.in_service;
	$("inServicePatient").textContent = serving
		? `${serving.username} — Ticket ${serving.ticket}`
		: "No patient is currently in service.";
	$("completeVisitBtn").disabled = !serving;
	$("serveNextBtn").disabled =
		Boolean(serving) || current.waiting_count === 0;	
   const list=$('queueList');list.replaceChildren();
   if(!current.entries.length){list.textContent='No users are waiting.';return;}
   current.entries.forEach((e,i)=>{
     const article=document.createElement('article');article.className='queue-admin-row';
     const position=document.createElement('div');position.className='queue-position-number';position.textContent=e.position;
     const copy=document.createElement('div');copy.className='queue-user-copy';
     const name=document.createElement('strong');name.textContent=e.username;
     const info=document.createElement('span');info.textContent=`Ticket ${e.ticket} · ${e.priority} priority · ~${e.estimated_wait} min`;
     copy.append(name,info);
     const actions=document.createElement('div');actions.className='queue-row-actions';
					const priorityLabel = document.createElement("label");
					priorityLabel.className = "queue-priority-field";
					const labelText = document.createElement("span");
					labelText.textContent = "Priority";
					const prioritySelect = document.createElement("select");
					prioritySelect.dataset.priority = "true";
					prioritySelect.dataset.entry = e.id;
					prioritySelect.setAttribute(
									"aria-label",
									`Change priority for ${e.username}`
					);
					for (const priority of ["high", "medium", "low"]) {
									const option = document.createElement("option");
									option.value = priority;
									option.textContent =
													priority.charAt(0).toUpperCase() +
													priority.slice(1);
									prioritySelect.append(option);
					}
					prioritySelect.value = e.priority;
					priorityLabel.append(labelText, prioritySelect);
					actions.append(priorityLabel);
     for(const [label,action] of [['Move Up','up'],['Move Down','down'],['Remove','remove']]){
       const btn=document.createElement('button');btn.type='button';btn.className='small-action-btn';btn.textContent=label;
       btn.dataset.entry=e.id;btn.dataset.action=action;
       if((action==='up'&&i===0)||(action==='down'&&i===current.entries.length-1))btn.disabled=true;
       actions.append(btn);
     }
     article.append(position,copy,actions);list.append(article);
   });
 }
 
 async function perform(callback){try{await callback();await refresh();}catch(e){message(e.message);}}
 $('queueServiceSelect').addEventListener('change',()=>perform(async()=>{}));
	$("serveNextBtn").addEventListener("click", () =>
					perform(async () => {
									const serviceId = $("queueServiceSelect").value;
									const patient = await api(
													`/queues/${encodeURIComponent(serviceId)}/call-next`,
													{ method: "POST" }
									);
									message(`${patient.username} is now in service.`);
					})
	);
	$("completeVisitBtn").addEventListener("click", () =>
					perform(async () => {
									const entryId = current?.in_service?.id;
									if (!entryId) {
													throw new Error(
																	"No patient is currently in service."
													);
									}
									const patient = await api(
													`/queues/entries/${encodeURIComponent(entryId)}/complete`,
													{ method: "POST" }
									);
									message(`${patient.username}'s visit is complete.`);
					})
	);
 $('toggleSelectedQueueBtn').addEventListener('click',()=>perform(async()=>{
   const s=services.find(x=>x.id===$('queueServiceSelect').value);
   await api('/services/'+encodeURIComponent(s.id)+'/status',{method:'PATCH',body:JSON.stringify({isOpen:!s.isOpen})});
   await loadServices();message('Queue availability updated.');
 }));
	
$("queueList").addEventListener("change", async (event) => {
    const select = event.target.closest(
        "select[data-priority]"
    );
    if (!select) return;
    const entryId = select.dataset.entry;
    const newPriority = select.value;
    const previous = current?.entries.find(
        entry => entry.id === entryId
    )?.priority;
    select.disabled = true;
    try {
        const updated = await api(
            `/queues/entries/${encodeURIComponent(entryId)}/priority`,
            {
                method: "PATCH",
                body: JSON.stringify({
                    priority: newPriority
                })
            }
        );
        await refresh();
        message(
            `${updated.username}'s priority changed to ${updated.priority}.`
        );
    } catch (error) {
        message("Priority update failed: " + error.message);
        try {
            await refresh();
        } catch (_) {
            select.value = previous || newPriority;
            select.disabled = false;
        }
    }
});

 $('queueList').addEventListener('click',e=>{
   const btn=e.target.closest('button[data-action]');if(!btn)return;
   perform(async()=>{
     const id=encodeURIComponent(btn.dataset.entry);
     if(btn.dataset.action==='remove'){
       if(!confirm('Remove this patient from the queue?'))return;
       await api('/queues/entries/'+id,{method:'DELETE'});
     }else await api('/queues/entries/'+id+'/move',{method:'PATCH',body:JSON.stringify({direction:btn.dataset.action})});
   });
 });
 $('menuBtn')?.addEventListener('click',()=>$('sidebar').classList.toggle('open'));
 $('adminUsername').textContent=localStorage.getItem('currentUser')||'Administrator';
 $('logoutBtn')?.addEventListener('click',()=>{localStorage.removeItem('currentUser');location.href='index.html';});
 loadServices().then(refresh).catch(e=>message('Backend unavailable: '+e.message));
})();
