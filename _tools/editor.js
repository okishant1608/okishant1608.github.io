"use strict";
const $ = id => document.getElementById(id);
const form = $("form");
let state, current = {room:"who is ishant"}, dirty = false, busy = false;
const kinds = {blog:"Blog post",project:"Project",note:"Note",log:"Log",resource:"Resource",update:"Update"};
function el(tag, text, parent) {
  const node = document.createElement(tag);
  node.textContent = text;
  parent.append(node);
  return node;
}
function button(parent, text, fn) {
  const b = el("button", text, parent);
  b.type = "button";
  b.onclick = fn;
  return b;
}
function message(text, error=false) {
  $("message").textContent = text;
  $("message").className = error ? "error" : "";
}
function change(value=true) {
  dirty = value;
  $("dirty").textContent = dirty ? "Unsaved changes" : "";
  if (dirty) message("");
}
async function api(req) {
  const res = await fetch("/api",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(req)});
  const data = await res.json();
  if (!res.ok) throw Error(data.error);
  return data;
}
function field(parent,label,key,value="",rows=0,type="text") {
  const wrap = el("label",label,parent);
  const input = el(rows ? "textarea":"input","",wrap);
  if (rows) input.rows=rows;
  else input.type=type;
  input.name=key;
  input.value=value;
  if (key==="body") input.id="body";
  return input;
}
function bookmark(group,[url,title,desc]) {
  const card = el("article","",group);
  field(card,"Title","title",title);
  field(card,"URL","url",url,0,"url");
  field(card,"Description","description",desc);
  const actions=el("div","",card);
  actions.className="row";
  button(actions,"Remove",()=>{card.remove();change()});
  button(actions,"↑ Up",()=>{if(card.previousElementSibling){group.insertBefore(card,card.previousElementSibling);change()}});
  button(actions,"↓ Down",()=>{if(card.nextElementSibling){group.insertBefore(card.nextElementSibling,card);change()}});
}
function navigate(next) {
  if (busy || (dirty && !confirm("Discard unsaved changes?"))) return;
  current=next;
  draw();
}
function draw() {
  change(false);
  message("");
  form.replaceChildren();
  for (const id of ["rooms","create","notes"]) $(id).replaceChildren();
  $("undo").disabled=!state.undo;
  $("undo").textContent=state.undo ? "Undo "+state.undo : "Undo edit";
  for (const room of Object.keys(state.rooms)) {
    const b=button($("rooms"),room,()=>navigate({room}));
    b.classList.toggle("active",current.room===room);
  }
  if (state.configured) {
    const select=el("select","",$("create"));
    select.setAttribute("aria-label","New entry type");
    for (const [kind,name] of Object.entries(kinds)) el("option",name,select).value=kind;
    button($("create"),"+ New entry",()=>navigate({kind:select.value,id:""}));
    for (const [id,n] of Object.entries(state.notes)) {
      const b=button($("notes"),(n.draft?"Draft · ":"Ready · ")+n.meta.title,()=>navigate({kind:n.meta.category,id}));
      b.classList.toggle("active",current.id===id);
    }
  } else el("p","Set up cave-publish to connect your Website folder.",$("notes"));
  $("crumb").textContent=current.room?"Homepage / Room":"Writing / "+kinds[current.kind];
  if (current.room) {
    $("heading").textContent=current.room;
    for (const [key,value] of Object.entries(state.rooms[current.room])) {
      if (Array.isArray(value)) {
        el("h2",key+"!",form);
        const group=el("div","",form);
        group.dataset.group=key;
        value.forEach(card=>bookmark(group,card));
        button(form,"+ Add bookmark",()=>{bookmark(group,["","",""]);change();group.lastChild.querySelector("input").focus()});
      } else field(form,key,key,value,["Description","Mandelbrot summary"].includes(key)?3:0);
    }
    if (["projects","larp","bookmarks"].includes(current.room))
      el("p","Use Writing to add "+({projects:"a project",larp:"a blog post or note",bookmarks:"a resource under work!"})[current.room]+".",form);
  } else {
    const n=state.notes[current.id], m=n?.meta || {};
    $("heading").textContent=m.title || "New "+kinds[current.kind].toLowerCase();
    field(form,"Title","title",m.title);
    field(form,"Date","date",m.date || state.today,0,"date");
    field(form,"Short description","description",m.description,2);
    field(form,"Tags, separated by commas","tags",m.tags?.join(", "));
    if (current.kind==="project") {
      field(form,"GitHub repository","repository",m.repository);
      field(form,"Project status","status",m.status);
    }
    const body=field(form,"Content · Markdown","body",n?.body,14);
    const assets=field(form,"Approved attachment filenames · one per line","assets",m.assets?.join("\n"),2);
    const picker=field(form,"Copy an image to Website/Assets and insert it here","image","",0,"file");
    picker.accept="image/png,image/jpeg,image/webp";
    picker.onchange=async()=>{
      const file=picker.files[0];
      if(!file || busy) return;
      if(file.size>11000000) return message("Choose an image under 11 MB.",true);
      busy=true;
      try {
        const data=await new Promise((resolve,reject)=>{
          const reader=new FileReader();
          reader.onload=()=>resolve(reader.result.split(",")[1]);
          reader.onerror=()=>reject(Error("Cannot read image."));
          reader.readAsDataURL(file);
        });
        const {name}=await api({action:"upload",data});
        assets.value=Array.from(new Set([...assets.value.split("\n"),name])).filter(Boolean).join("\n");
        body.setRangeText("![[Assets/"+name+"]]",body.selectionStart,body.selectionEnd,"end");
        change();
        message("Image copied to Website/Assets. Save the note to keep the reference.");
      } catch(err) {message(err.message,true)}
      finally {busy=false;picker.value=""}
    };
    const status=el("select","",el("label","Include in the next site build?",form));
    status.name="visibility";
    el("option","No · Keep as draft",status).value="draft";
    el("option","Yes · Ready for publication",status).value="ready";
    status.value=n && !n.draft?"ready":"draft";
  }
}
function payload(action) {
  const values=Object.fromEntries(new FormData(form));
  delete values.image;
  if (!current.room) values.assets=values.assets.split("\n").map(x=>x.trim()).filter(Boolean);
  if (!current.room) return {...current,...values,action,version:state.notes[current.id]?.version,draft:values.visibility==="draft"};
  const fields={};
  for(const key of Object.keys(state.rooms[current.room])) fields[key]=values[key];
  for(const group of form.querySelectorAll("[data-group]")) {
    fields[group.dataset.group]=Array.from(group.children,c=>["url","title","description"].map(k=>c.querySelector('[name="'+k+'"]').value));
  }
  return {action,...current,fields,version:state.version};
}
async function run(action) {
  if (busy) return;
  if (action==="undo" && !confirm("Restore the previous file and discard unsaved edits?")) return;
  const req=["state","undo"].includes(action)?{action}:payload(action);
  if (action==="save" && req.draft===false && !confirm("Include this entry in the next public build? Saving stays local.")) return;
  busy=true;
  $("work").inert=true;
  message("Working…");
  try {
    const result=await api(req);
    if (action==="preview") {
      document.querySelector("iframe").src=result.url;
      $("viewer").showModal();
      message("Preview only. Music playback and scripts are disabled.");
    } else {
      if (action==="save" && current.id==="") current.id=result.savedId;
      state=result;
      draw();
      if (action!=="state") message(action==="undo"?"Previous version restored.":"Saved locally. Your live site is unchanged.");
    }
  } catch (err) {message(err.message,true)}
  finally {busy=false;$("work").inert=false}
}
form.oninput=()=>change();
form.onsubmit=e=>e.preventDefault();
$("reset").onclick=()=>navigate(current);
$("save").onclick=()=>run("save");
$("preview").onclick=()=>run("preview");
$("undo").onclick=()=>run("undo");
$("help").onclick=()=>$("guide").showModal();
$("size").onclick=()=>$("size").textContent=document.querySelector("iframe").classList.toggle("mobile")?"Full width":"Mobile width";
document.querySelectorAll(".close").forEach(b=>b.onclick=()=>b.closest("dialog").close());
window.onbeforeunload=e=>{if(dirty){e.preventDefault();e.returnValue=true}};
run("state");

const release=$("release");
$("cancelRelease").onclick=()=>release.close();
release.oncancel=e=>{if(busy)e.preventDefault()};
$("publish").onclick=()=>{
  if (busy || !state) return;
  if (dirty) return message("Save or reset this form before publishing.",true);
  release.showModal();
  publishStep({action:"review"});
};

async function publishStep(req) {
  if (busy) return;
  busy=true;
  $("cancelRelease").disabled=true;
  const status=$("releaseStatus"), changes=$("changes"), actions=$("releaseActions");
  actions.replaceChildren();
  changes.replaceChildren();
  $("releaseTitle").textContent="Publish to GitHub";
  status.className="";
  status.textContent={review:"Building the site and checking links…",commit:"Checking the reviewed files and creating a local commit…",push:"Pushing the reviewed commit to GitHub…"}[req.action];
  try {
    const data=await api(req);
    if (data.pushed) {
      $("releaseTitle").textContent="Pushed to GitHub";
      status.textContent="Commit "+data.pushed.slice(0,8)+" reached main. GitHub Pages deployment may still be running.";
      const link=el("a","Open website ↗",actions);
      link.href="https://okishant1608.github.io/";
      link.target="_blank";
      link.rel="noreferrer";
      return;
    }
    const entries=Object.entries(data.paths);
    $("releaseTitle").textContent=data.commit?"Push local commit?":"Review changes";
    status.textContent=data.commit
      ? "Commit "+data.commit.slice(0,8)+" is saved locally. Push these files to the public repository? Close to keep the commit local."
      : entries.length+" changed file(s) across the saved homepage and all ready entries. Expand a file to review it. The next step creates a local commit.";
    for (const [path,item] of entries) {
      const detail=el("details","",changes);
      el("summary",item.action+" · "+path,detail);
      el("pre",item.diff || "No text preview available.",detail);
    }
    if (data.commit) {
      button(actions,"Push to GitHub",()=>publishStep({action:"push",commit:data.commit,token:data.token})).className="primary";
    } else {
      let removal;
      if (data.removals.length) {
        const label=el("label","Remove these files locally or from the published site? "+data.removals.join(", "),actions);
        removal=document.createElement("input");
        removal.type="checkbox";
        label.prepend(removal);
      }
      const commit=button(actions,"Commit locally",()=>publishStep({action:"commit",token:data.token,remove:!!removal?.checked}));
      commit.className="primary";
      if(removal) {
        commit.disabled=true;
        removal.onchange=()=>commit.disabled=!removal.checked;
      }
    }
    if (req.action==="commit") {
      state=await api({action:"state"});
      draw();
    }
  } catch(err) {
    status.className="error";
    status.textContent=err.message;
    button(actions,"Review again",()=>publishStep({action:"review"}));
  } finally {
    busy=false;
    $("cancelRelease").disabled=false;
  }
}
