"use strict";
const $=id=>document.getElementById(id), form=$("form"), cv=$("canvas"), ctx=cv.getContext("2d");
const palette={ocean:"#427c89",ice:"#edf0dc",tundra:"#aab39c",taiga:"#466e56",steppe:"#b7b76c",grassland:"#91ad68",temperate_forest:"#567f52",desert:"#e0c58a",savanna:"#c9ae63",rainforest:"#317350"};
const bands=[[-5000,"#153f51"],[-1200,"#255e70"],[-400,"#478795"],[-1,"#86b6ac"],[0,"#c9cb92"],[160,"#a4b67c"],[460,"#7f9e66"],[800,"#a4a675"],[1200,"#bdab83"],[1600,"#aa967c"],[2250,"#ddd5ba"],[3200,"#f5f0d9"]];
const rgb=s=>[1,3,5].map(i=>parseInt(s.slice(i,i+2),16));
const steps=bands.map(([n,s])=>[n,rgb(s)]), hues=Object.fromEntries(Object.entries(palette).map(([k,v])=>[k,rgb(v)]));
let w,mode="terrain",lock=false,position=null,busy=false;
const profile=$("profile");
function profileHint(){$("profileNote").textContent=profile.selectedOptions[0].dataset.note}
profile.onchange=profileHint;profileHint();
let selected=null;
function markers(factor){
 if(!$("citiesOn").checked)return;
 for(const c of w.cities||[]){
  const x=(c.x+.5)*factor,y=(c.y+.5)*factor,active=c===selected;
  ctx.beginPath();ctx.arc(x,y,active?7:4.7,0,Math.PI*2);ctx.fillStyle=active?"#ffc077":"#542b25";ctx.fill();
  ctx.strokeStyle=active?"#331b14":"#ffe6b1";ctx.lineWidth=2;ctx.stroke();
 }
 if(selected){const x=(selected.x+.5)*factor,y=(selected.y+.5)*factor;
  ctx.font="bold 14px Georgia";const width=ctx.measureText(selected.name).width+14;
  const left=Math.max(0,Math.min(cv.width-width,x+9)),top=Math.max(0,Math.min(cv.height-22,y-25));
  ctx.fillStyle="#262d26";ctx.fillRect(left,top,width,21);ctx.fillStyle="#ffe6b1";ctx.fillText(selected.name,left+7,top+15);}
}
function cityCard(){
 $("citySelect").value=selected?selected.id:"";
 if(!selected){$("cityInfo").textContent=w.cities?.length?"Выберите город из списка или нажмите на его маркер.":"На этой карте нет городов.";return}
 const c=selected;
 $("cityInfo").textContent=`${c.kind_ru} · X ${c.x} / Y ${c.y} · ${c.elevation_m} м · ${w.legend[c.climate_zone]}. `+
 (c.nearest_river?`До реки: ${c.river_distance_cells} кл.; водосбор: ${c.nearest_river.catchment_cells} кл. `:"Доступной по суше реки нет. ")+c.site_notes.join(" · ");
}
function cityIndex(){const m=w.city_generation;
 $("cityTotal").textContent=`${m.placed} / ${m.requested}`;
 $("citySelect").replaceChildren(new Option("Выбрать город…",""),...w.cities.map(c=>new Option(c.name+" · "+c.kind_ru,c.id)));
 $("citySelect").disabled=!m.placed;selected=null;cityCard();}
$("citySelect").onchange=()=>{selected=w.cities.find(c=>c.id===$("citySelect").value)||null;
 if(selected){$("citiesOn").checked=true;position=[selected.x,selected.y];lock=true}else{position=null;lock=false}cityCard();inspect();draw();};
$("citiesOn").onchange=()=>{if(!$("citiesOn").checked&&selected){selected=null;position=null;lock=false;cityCard();inspect()}draw()};
function terrainColor(h){
 let i=1;while(i<steps.length-1&&h>steps[i][0])i++;
 const [a,c]=steps[i-1],[b,d]=steps[i],t=Math.min(1,Math.max(0,(h-a)/(b-a)));
 return c.map((v,k)=>v+(d[k]-v)*t);
}
function draw(){
 if(!w)return;
 const W=w.width,H=w.height,z=w.elevation_m;
 // Raster interpolation and shaded relief are display-only: JSON always keeps original cells.
 const factor=Math.min(9,Math.max(1,Math.floor(1350/Math.max(W,H))));
 const nx=cv.width=W*factor,ny=cv.height=H*factor,img=ctx.createImageData(nx,ny);
 for(let py=0,k=0;py<ny;py++){
  const y=Math.min(H-1,Math.max(0,(py+.5)/factor-.5)),j=Math.floor(y),j1=Math.min(j+1,H-1),v=y-j;
  for(let px=0;px<nx;px++,k+=4){
   const x=Math.min(W-1,Math.max(0,(px+.5)/factor-.5)),i=Math.floor(x),i1=Math.min(i+1,W-1),u=x-i;
   const a=z[j][i],b=z[j][i1],c=z[j1][i],d=z[j1][i1],h=(1-v)*(a+(b-a)*u)+v*(c+(d-c)*u);
   const dx=(b-a)*(1-v)+(d-c)*v,dy=(c-a)*(1-u)+(d-b)*u,ix=Math.round(x),iy=Math.round(y);
   const clr=mode==="terrain"?terrainColor(h):hues[w.climate_zone[iy][ix]];
   let light=1+Math.tanh((dx+dy)*.005)*.20;
   // Fine contours at fixed metric intervals; shore highlighted separately.
   const spacing=h>0?160:120,gradient=Math.hypot(dx,dy)/factor;
   if(mode==="terrain"&&Math.abs(h/spacing-Math.round(h/spacing))*spacing<Math.min(14,gradient*.6))light*=h>0?.81:.91;
   if(Math.abs(h)<Math.min(28,gradient*1.35))light*=1.17;
   light+=(((Math.imul(px+1,73856093)^Math.imul(py+1,19349663))>>>0)%17-8)*.0019;
   const river=$river.checked&&w.river[iy][ix]>0&&z[iy][ix]>0&&h>0;
   for(let p=0;p<3;p++)img.data[k+p]=river?(clr[p]*.28+[56,125,151][p]*.72)*light:clr[p]*light;
   img.data[k+3]=255;
  }
 }
 ctx.putImageData(img,0,0);
 if($("grid").checked){ctx.strokeStyle="rgba(22,39,35,.28)";ctx.lineWidth=.65;ctx.beginPath();for(let x=0;x<nx;x+=factor){ctx.moveTo(x,0);ctx.lineTo(x,ny)}for(let y=0;y<ny;y+=factor){ctx.moveTo(0,y);ctx.lineTo(nx,y)}ctx.stroke()}
 if(lock&&position){ctx.strokeStyle="#fff";ctx.lineWidth=1.5;ctx.strokeRect(position[0]*factor,position[1]*factor,factor,factor)}
 markers(factor);
 const items=mode==="terrain"?[["Глубины","#255e70"],["Шельф","#86b6ac"],["Низины","#a4b67c"],["Возвышенности","#bdab83"],["Вершины","#ddd5ba"]]:Object.entries(w.legend).filter(([k])=>w.climate_zone.some(row=>row.includes(k))).map(([k,v])=>[v,palette[k]]);
 $("legendtitle").textContent=mode==="terrain"?"ШКАЛА ВЫСОТ":"ПРИРОДНЫЕ ЗОНЫ";
 $("key").replaceChildren(...items.map(([name,color])=>{const el=document.createElement("span"),sw=document.createElement("i");el.className="chip";sw.style.background=color;el.append(sw,name);return el}));
}
const $river=$("rivers");
function inspect(){if(!position){$("inspect").textContent="Наведите курсор или коснитесь карты";return}const [x,y]=position;
 $("inspect").textContent=`${lock?"Закреплено · ":""}X ${x} / Y ${y}  ·  ${w.elevation_m[y][x]} м  ·  ${w.legend[w.climate_zone[y][x]]}  ·  ${w.river[y][x]?`Водосбор: ${w.river[y][x]} кл.`:"Без русла"}`;}
function show(world,onlyCities=false){w=world;if(!onlyCities)form.elements.seed.value=w.seed;$("sheetId").textContent="№ "+w.seed;position=null;lock=false;cityIndex();inspect();draw();$("download").disabled=false;
 const label=Array.from(profile.options).find(o=>o.value===w.terrain_type)?.textContent||"Сбалансированный";
 $("sheetId").textContent=`${label} · № ${w.seed}`;
 const count=w.elevation_m.flat().filter(v=>v>0).length;$("stats").textContent=`${w.width} × ${w.height} КЛ.  /  СУША ${Math.round(count*100/w.width/w.height)}%`;}
function pointer(e){const r=cv.getBoundingClientRect(),s=Math.min(r.width/cv.width,r.height/cv.height),left=r.left+(r.width-cv.width*s)/2,top=r.top+(r.height-cv.height*s)/2;
 const x=Math.floor((e.clientX-left)*w.width/(cv.width*s)),y=Math.floor((e.clientY-top)*w.height/(cv.height*s));return x>=0&&y>=0&&x<w.width&&y<w.height?[x,y]:null}
cv.onpointermove=e=>{if(!lock&&w){position=pointer(e);inspect()}};cv.onpointerleave=()=>{if(!lock){position=null;inspect()}};
cv.onclick=e=>{if(!w)return;let next=pointer(e);if(!next)return;
 const r=cv.getBoundingClientRect(),s=Math.min(r.width/cv.width,r.height/cv.height),f=cv.width/w.width,
 px=(e.clientX-r.left-(r.width-cv.width*s)/2)/s,py=(e.clientY-r.top-(r.height-cv.height*s)/2)/s;
 let nearest=null,best=Math.max(6,5/s);if($("citiesOn").checked)for(const c of w.cities){const d=Math.hypot((c.x+.5)*f-px,(c.y+.5)*f-py);if(d<=best){nearest=c;best=d}}
 if(nearest){selected=nearest;next=[nearest.x,nearest.y];lock=true}else{selected=null;lock=!lock||String(next)!==String(position)}position=next;cityCard();inspect();draw()};
cv.onkeydown=e=>{if(!w||!["ArrowRight","ArrowLeft","ArrowUp","ArrowDown"].includes(e.key))return;e.preventDefault();let [x,y]=position||[0,0];position=[Math.max(0,Math.min(w.width-1,x+(e.key==="ArrowRight")-(e.key==="ArrowLeft"))),Math.max(0,Math.min(w.height-1,y+(e.key==="ArrowDown")-(e.key==="ArrowUp")))];selected=$("citiesOn").checked?w.cities.find(c=>c.x===position[0]&&c.y===position[1])||null:null;cityCard();lock=true;inspect();draw()};
for(const m of ["terrain","climate"])$(m).onclick=()=>{mode=m;for(const k of ["terrain","climate"]){$(k).classList.toggle("active",m===k);$(k).setAttribute("aria-pressed",m===k)}draw()};
$river.onchange=draw;$("grid").onchange=draw;
for(const el of form.querySelectorAll("input[type=range]"))el.oninput=()=>el.previousElementSibling.value=el.value;
async function build(random,onlyCities=false){
 if(busy)return;
 if((!onlyCities&&!form.reportValidity())||!$("settle").reportValidity())return;
 const qs=new URLSearchParams(new FormData(form));if(onlyCities){for(const k of [...qs.keys()])qs.set(k,w[k]);}
 if(random)qs.delete("seed");for(const [k,v] of new FormData($("settle")))qs.set(k,v);
 const feedback=$(onlyCities?"settleStatus":"status");$("status").textContent=$("settleStatus").textContent="";
 busy=true;$("build").disabled=$("random").disabled=$("settleBtn").disabled=true;feedback.textContent=onlyCities?"Подбираем площадки…":"Вычисляем рельеф и водосбор…";
 try{const base=window.endpoint.startsWith("__")?"":window.endpoint.replace(/\/$/,"");
 const r=await fetch(base+"/api/world?"+qs,{cache:"no-store"});const data=await r.json();if(!r.ok||!data.city_generation)throw Error(data.error||"Сервер не вернул карту с городами.");show(data,onlyCities);const m=data.city_generation;feedback.textContent=`${onlyCities?"Расселение готово.":"Карта построена."} Городов: ${m.placed} из ${m.requested}.`+(m.shortfall?" Не хватило подходящих площадок.":"")}
 catch(e){feedback.textContent="Не удалось обновить карту: "+e.message}finally{busy=false;$("build").disabled=$("random").disabled=$("settleBtn").disabled=false}}
form.onsubmit=e=>{e.preventDefault();build(false)};$("random").onclick=()=>build(true);
$("settle").onsubmit=e=>{e.preventDefault();build(false,true)};
$("download").onclick=()=>{const a=document.createElement("a"),url=URL.createObjectURL(new Blob([JSON.stringify(w)],{type:"application/json"}));a.href=url;a.download=`world-${w.seed}.json`;a.click();setTimeout(()=>URL.revokeObjectURL(url),2000)};
show(window.initialWorld);
