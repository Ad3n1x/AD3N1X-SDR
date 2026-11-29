const $=s=>document.querySelector(s), $$=s=>document.querySelectorAll(s), DB="adenix_sdr_v1", SK="adenix_sdr_settings_v1";
let leads=JSON.parse(localStorage.getItem(DB)||"[]"), cfg=JSON.parse(localStorage.getItem(SK)||'{"api":"","sender":"Your company team","tone":"professional and concise"}'), found=[];
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const save=()=>{localStorage.setItem(DB,JSON.stringify(leads));render()};
function settings(){cfg={api:$("#api").value.trim(),sender:$("#sender").value.trim(),tone:$("#tone").value};localStorage.setItem(SK,JSON.stringify(cfg));sessionStorage.setItem("adenix_admin",$("#admin").value)}
function key(){return $("#admin").value||sessionStorage.getItem("adenix_admin")||""}
function apiErrorMessage(payload,fallback="API request failed"){const detail=payload?.detail??payload?.message;if(Array.isArray(detail))return detail.map(x=>typeof x==="string"?x:(x?.msg||JSON.stringify(x))).join("; ");if(typeof detail==="string")return detail;if(detail&&typeof detail==="object")return detail.msg||detail.message||JSON.stringify(detail);return fallback;}
async function call(path,data){if(!$("#api").value.trim())throw Error("Set API URL in Settings.");let r=await fetch($("#api").value.replace(/\/$/,"")+path,{method:data?"POST":"GET",headers:{"Content-Type":"application/json","X-Admin-Key":key()},body:data?JSON.stringify(data):undefined});let j=await r.json().catch(()=>({}));if(!r.ok)throw Error(apiErrorMessage(j));return j}
async function cloudRequest(path,method="GET",data=null){
  const base=$("#api").value.trim();
  if(!base)throw Error("Set the API URL in Settings.");
  const r=await fetch(base.replace(/\/$/,"")+path,{method,headers:{"Content-Type":"application/json","X-Admin-Key":key()},body:data?JSON.stringify(data):undefined});
  const j=await r.json().catch(()=>({}));
  if(!r.ok)throw Error(apiErrorMessage(j,"Cloud CRM request failed"));
  return j;
}
function cloudBadge(message,ok=false){const el=$("#cloudStatus");if(el){el.textContent=message;el.classList.toggle("online",ok);}}
async function persistLead(p,create=false){
  try{
    const result=await cloudRequest(create?"/crm/prospects":"/crm/prospects/"+encodeURIComponent(p.id),create?"POST":"PATCH",p);
    if(result.prospect)Object.assign(p,result.prospect);
    cloudBadge("● CLOUD CONNECTED",true);
    return true;
  }catch(e){cloudBadge("● LOCAL ONLY · "+e.message,false);return false;}
}
async function syncCloud(){
  if(!$("#api").value.trim()||!key()){cloudBadge("● SIGN IN TO SYNC");return;}
  try{
    cloudBadge("● CONNECTING…");
    const data=await cloudRequest("/crm/prospects");
    const cloud=data.results||[];
    if(cloud.length){leads=cloud;}
    else if(leads.length){
      for(const p of leads)await cloudRequest("/crm/prospects","POST",p);
    }
    localStorage.setItem(DB,JSON.stringify(leads));render();
    cloudBadge("● CLOUD CONNECTED",true);
  }catch(e){cloudBadge("● CLOUD OFFLINE · "+e.message,false);}
}
function nav(id){$$(".tab").forEach(x=>x.classList.toggle("show",x.id===id));$$("nav button").forEach(x=>x.classList.toggle("active",x.dataset.tab===id));$("#title").textContent=id[0].toUpperCase()+id.slice(1)}
$$("nav button").forEach(b=>b.onclick=()=>nav(b.dataset.tab));$$("[data-jump]").forEach(b=>b.onclick=()=>nav(b.dataset.jump));
function pending(){return leads.reduce((n,p)=>n+(p.drafts||[]).filter(d=>d.status==="pending").length,0)}
function render(){let high=leads.filter(p=>p.fit==="high").length;$("#total").textContent=leads.length;$("#high").textContent=high;$("#pending").textContent=pending();$("#contacted").textContent=leads.filter(p=>p.status==="contacted").length;$("#recent").innerHTML=leads.slice(-5).reverse().map(p=>row(p)).join("")||"No prospects yet. Start by discovering businesses.";$("#prospectList").innerHTML=leads.map(p=>row(p,true)).join("")||"No prospects saved.";let drafts=[];leads.forEach(p=>(p.drafts||[]).forEach((d,i)=>{if(["pending","approved"].includes(d.status))drafts.push({p,d,i})}));$("#draftList").innerHTML=drafts.map(x=>"<div class=\"card\"><b>"+esc(x.p.name)+" · "+esc(x.d.subject||"Outreach draft")+"</b><p>"+esc(x.d.message)+"</p>"+(x.d.status==="pending"?"<button onclick=\"editDraft(\'"+x.p.id+"\","+x.i+")\">Review / edit</button><button onclick=\"approve(\'"+x.p.id+"\","+x.i+")\">Mark approved</button><button onclick=\"dismiss(\'"+x.p.id+"\","+x.i+")\">Dismiss</button>":"<p><b>Approved · awaiting send</b></p><button onclick=\"sendApproved(\'"+x.p.id+"\","+x.i+")\">Send one email via Brevo</button>")+"</div>").join("")||"No drafts awaiting review."}
function row(p,full=false){return `<div class="card"><b>${esc(p.name)}</b> <span class="fit">${esc(p.fit||"unscored")} ${p.score??""}</span><p>${esc(p.category||"business")} · ${esc(p.location||"Location unknown")} · ${esc(p.status||"new")}</p>${full?`<button onclick="manage('${p.id}')">Manage</button>`:""}</div>`}
async function add(p){if(leads.some(x=>x.name.toLowerCase()===p.name.toLowerCase()&&x.location===p.location))return;const item={...p,id:crypto.randomUUID(),status:"new",drafts:[],activities:[]};leads.push(item);save();await persistLead(item,true);save()}
const legacySearchButton=$("#search");
if(legacySearchButton) legacySearchButton.onclick=async()=>{try{$("#discoverMsg").textContent="Searching…";let d=await call("/discover",{place:$("#place").value,category:$("#category").value,limit:25});found=d.results;$("#discoverMsg").textContent=`Found ${d.count} public listings. Verify details before contact.`;$("#results").innerHTML=found.map((p,i)=>`<div class="card"><b>${esc(p.name)}</b><p>${esc(p.category)} · ${esc(p.location||"")}</p><small>${esc(p.website||p.public_contact||"No public contact listed")}</small><br><button onclick="saveLead(${i})">Add prospect</button></div>`).join("")||"No listings found."}catch(e){$("#discoverMsg").textContent=e.message}};
window.saveLead=async i=>{await add(found[i]);alert("Prospect saved to your CRM.")};
window.newLead=async()=>{const name=prompt("Business / prospect name");if(!name||!name.trim())return;const category=prompt("Business category (optional)")||"";const location=prompt("Location (optional)")||"";const website=prompt("Website (optional)")||"";const contact=prompt("Public email or phone (optional)")||"";await add({name:name.trim(),category,location,website,public_contact:contact});};
window.manage=id=>{let p=leads.find(x=>x.id===id);let html=`<div><h3>${esc(p.name)}</h3><p>${esc(p.category)} · ${esc(p.location)}</p><button class="primary" onclick="qualify('${id}')">Qualify</button><button onclick="research('${id}')">Research</button><button onclick="draft('${id}')">Prepare outreach</button><div id="detail"></div><p>Pipeline status</p><select id="status"><option>new</option><option>reviewed</option><option>contacted</option><option>replied</option><option>qualified</option><option>closed</option><option>do_not_contact</option></select><button onclick="statusSave('${id}')">Save status</button></div>`;html=html.replace('<div id="detail"></div>','<div id="detail"></div><h4>Activity timeline</h4><div class="activity-log">'+(p.activities||[]).slice().reverse().map(a=>'<p><small>'+esc(a.created_at||"")+'</small><br>'+esc(a.note)+'</p>').join("")+'</div><textarea id="activityNote" placeholder="Add a note or log an interaction"></textarea><button onclick="addActivity(\''+id+'\')">Add activity</button>');$("#modal").innerHTML=html;$("#modal").classList.remove("hide");$("#status").value=p.status||"new"};
window.statusSave=async id=>{const p=leads.find(x=>x.id===id);p.status=$("#status").value;save();await persistLead(p);save();$("#modal").classList.add("hide")};
window.addActivity=async id=>{const p=leads.find(x=>x.id===id),note=$("#activityNote").value.trim();if(!note)return;try{const r=await cloudRequest("/crm/prospects/"+encodeURIComponent(id)+"/activities","POST",{kind:"note",note});p.activities=r.prospect.activities||[...(p.activities||[]),r.activity];save();manage(id);}catch(e){alert(e.message)}};
window.qualify=async id=>{let p=leads.find(x=>x.id===id);$("#detail").textContent="Scoring…";try{let d=await call("/qualify",{prospect:p});Object.assign(p,{score:d.score,fit:d.fit,reasons:d.reasons,unknowns:d.unknowns});save();await persistLead(p);$("#detail").innerHTML=`<p><b>${esc(d.fit)} · ${d.score}/100</b></p><p>${(d.reasons||[]).map(esc).join("<br>")}</p><p>Unknowns: ${(d.unknowns||[]).map(esc).join(", ")}</p>`}catch(e){$("#detail").textContent=e.message}};
window.research=async id=>{let p=leads.find(x=>x.id===id);$("#detail").textContent="Researching…";try{let d=await call("/research",{prospect:p});p.research=d;save();await persistLead(p);$("#detail").innerHTML=`<p><b>${esc(d.summary)}</b></p><p>${(d.observed_signals||[]).map(esc).join("<br>")}</p><p>${(d.possible_product_value||d.possible_quickcart_value||[]).map(esc).join("<br>")}</p><p>Verify: ${(d.questions_to_verify||[]).map(esc).join("; ")}</p>`}catch(e){$("#detail").textContent=e.message}};
window.draft=async id=>{let p=leads.find(x=>x.id===id);$("#detail").textContent="Preparing draft…";try{let d=await call("/draft",{prospect:p,channel:"email",tone:cfg.tone,sender_name:cfg.sender});p.drafts.push({...d,status:"pending"});save();await persistLead(p);$("#detail").innerHTML=`<p><b>${esc(d.subject)}</b></p><p>${esc(d.message)}</p><small>Saved for human review. Not sent.</small>`}catch(e){$("#detail").textContent=e.message}};
window.editDraft=(id,i)=>{let p=leads.find(x=>x.id===id),d=p.drafts[i];$("#modal").innerHTML=`<div><h3>Review draft · ${esc(p.name)}</h3><input id="subj" value="${esc(d.subject)}"><textarea id="msg">${esc(d.message)}</textarea><button class="primary" onclick="saveDraft('${id}',${i})">Save edits</button><button onclick="approve('${id}',${i})">Mark approved</button></div>`;$("#modal").classList.remove("hide")};
window.saveDraft=async(id,i)=>{let p=leads.find(x=>x.id===id),d=p.drafts[i];d.subject=$("#subj").value;d.message=$("#msg").value;save();await persistLead(p);save();$("#modal").classList.add("hide")};
window.approve=async(id,i)=>{const p=leads.find(x=>x.id===id);p.drafts[i].status="approved";save();await persistLead(p);save();alert("Marked approved.")};
window.dismiss=async(id,i)=>{const p=leads.find(x=>x.id===id);p.drafts[i].status="dismissed";save();await persistLead(p);save()};
window.sendApproved=async(id,i)=>{let p=leads.find(x=>x.id===id),d=p?.drafts?.[i];if(!p||!d||d.status!=="approved")return;if(!confirm("Send this one approved email to "+(p.public_contact||"the listed public contact")+"?"))return;try{let result=await call("/send-email",{recipient:p.public_contact,subject:d.subject||"QuickCart",message:d.message,approved:true});d.status="sent";d.sentAt=new Date().toISOString();d.messageId=result.messageId;p.status="contacted";save();await persistLead(p);save();alert("Brevo accepted the email for delivery.")}catch(e){alert(e.message)}};
$("#save").onclick=async()=>{settings();$("#testMsg").textContent="Settings saved. Connecting cloud CRM…";await syncCloud();};
$("#test").onclick=async()=>{try{let d=await fetch($("#api").value.replace(/\/$/,"")+"/health").then(r=>r.json());await syncCloud();let c=await cloudRequest("/crm/status");let s=await cloudRequest("/discovery/status");$("#testMsg").textContent="Connected. Gemini: "+d.ai_configured+" · CRM: "+c.database+" · Online Exa: "+(s.online.configured?"ready":"key missing")+" · Local: "+(s.local.geoapify_configured?"Geoapify + Overpass fallback":"Overpass fallback")}catch(e){$("#testMsg").textContent="Could not connect to API."}};
$("#export").onclick=()=>{let keys=["name","category","website","location","public_contact","fit","score","status"];let csv=[keys.join(","),...leads.map(p=>keys.map(k=>'"'+String(p[k]??"").replace(/"/g,'""')+'"').join(","))].join("\r\n");let a=document.createElement("a");a.href=URL.createObjectURL(new Blob([csv],{type:"text/csv"}));a.download="adenix-sdr-prospects.csv";a.click()};
$("#filter").oninput=()=>{$("#prospectList").innerHTML=leads.filter(p=>JSON.stringify(p).toLowerCase().includes($("#filter").value.toLowerCase())).map(p=>row(p,true)).join("")};
function init(){if(cfg.api)$("#api").value=cfg.api;$("#sender").value=cfg.sender||"Your company team";$("#tone").value=cfg.tone||"professional and concise";$("#admin").value=sessionStorage.getItem("adenix_admin")||"";render()}init();syncCloud();


const findMatchesButton=$("#findMatches");
if(findMatchesButton) findMatchesButton.onclick=async()=>{
  const companyUrl=$("#productUrl").value.trim();
  const place=$("#targetPlace").value.trim();
  if(!companyUrl){$("#productSearchMsg").textContent="Paste the website for your company or product first.";return;}
  if(!place){$("#productSearchMsg").textContent="Enter a city or region where you want to find customers.";return;}
  const radiusInput=$("#radiusKm");
  const radius=Number(radiusInput?.value||10);
  if(!Number.isInteger(radius)||radius<1||radius>50){$("#productSearchMsg").textContent="Local search radius must be between 1 and 50 km. Set it to 50 km or less and try again.";radiusInput?.focus();return;}
  findMatchesButton.disabled=true;
  $("#productSearchMsg").textContent="Analysing your offering, searching online companies and local businesses, then qualifying the matches…";
  $("#productSearchResults").innerHTML="";
  try{
    const result=await cloudRequest("/discover-for-offering","POST",{company_url:companyUrl,place,limit:30,radius_km:radius});
    const profile=result.product_profile||{};
    const crm=await cloudRequest("/crm/prospects");
    leads=crm.results||[];
    localStorage.setItem(DB,JSON.stringify(leads));render();
    cloudBadge("● CLOUD CONNECTED",true);
    const stats=result.source_stats||{};
    const sourceLine="Local: "+(stats.local_count??0)+" via "+(stats.local_provider||"unavailable")+" · Online: "+(stats.online_count??0)+" via "+(stats.online_provider||"not configured");
    $("#productSearchMsg").textContent=(result.notice||("Found "+result.count+" prospects. "+result.saved+" new prospects saved to CRM."))+" Drafts prepared for review: "+(result.drafts_prepared??0)+". "+(result.drafts_skipped_no_email??0)+" saved prospects had no public email for an email draft. "+sourceLine;
    const summary='<div class="card"><b>Offering analysed: '+esc(profile.product_name||"Product")+'</b><p>'+esc(profile.product_summary||"")+'</p><p><b>Ideal customer types:</b> '+((profile.ideal_customer_categories||[]).map(esc).join(", ")||"Not identified")+'</p></div>';
    const cards=(result.results||[]).map(p=>'<div class="card"><b>'+esc(p.name)+'</b><span class="fit">'+esc(p.fit||"unscored")+' · '+(p.score??0)+'/100</span><p>'+esc(p.category||"business")+' · '+esc(p.location||"Location unknown")+'</p><small>Source: '+esc((p.discovery_sources||[]).join(", ")||p.source_type||"public web")+'</small><p>'+esc(p.reasons?.join("; ")||"No strong fit signals identified.")+'</p><p><b>Public contact:</b> '+esc(p.public_contact||"Not listed")+'<br><b>Website:</b> '+(p.website?'<a href="'+esc(p.website)+'" target="_blank" rel="noopener noreferrer">'+esc(p.website)+'</a>':"Not listed")+'</p><small>'+(p.saved?"Saved to CRM":"Not saved · low or uncertain fit")+'</small></div>').join("");
    $("#productSearchResults").innerHTML=summary+cards||"No matching businesses found.";
  }catch(e){$("#productSearchMsg").textContent=e.message;}
  finally{findMatchesButton.disabled=false;}
};
