"""GibLab veb-sahifasida bajariladigan JS qadamlar.

GibLabPP' (C#) dan o'zgarishsiz ko'chirilgan — sinalgan, ishlayotgan qadamlar.
Muallif: ziyoxoja-06.
"""

HELPERS = r'''
const G={};
G.sleep=ms=>new Promise(r=>setTimeout(r,ms));
G.vis=e=>!!(e&&e.offsetParent);
G.ev=(el,types)=>{const r=el.getBoundingClientRect();for(const t of types)el.dispatchEvent(new MouseEvent(t,{bubbles:true,cancelable:true,view:window,clientX:r.x+Math.min(5,r.width/2),clientY:r.y+r.height/2,button:0,detail:t==='dblclick'?2:1}));};
G.click=el=>G.ev(el,['mousedown','mouseup','click']);
G.dbl=el=>G.ev(el,['mousedown','mouseup','click','mousedown','mouseup','click','dblclick']);
G.until=async(fn,ms,what)=>{const t=Date.now();while(Date.now()-t<ms){try{const v=fn();if(v)return v;}catch(e){}await G.sleep(150);}throw new Error('Kutish vaqti tugadi: '+what);};
G.byTitle=(t,root)=>[...(root||document).querySelectorAll('[title]')].find(e=>G.vis(e)&&e.title.startsWith(t));
G.dialogs=()=>[...document.querySelectorAll('.gwt-PopupPanel')].filter(e=>G.vis(e)&&e.style.visibility!=='hidden');
G.ppDialog=()=>G.dialogs().find(d=>/Постпроцессор/.test(d.innerText)&&d.querySelector('td.num'));
G.rowById=id=>{const td=[...document.querySelectorAll('td.num')].find(t=>G.vis(t)&&t.title==='ID: '+id);return td&&td.parentElement;};
G.cells=tr=>[...tr.children].filter(c=>c.tagName==='TD');
G.btn=(root,names)=>{const tds=[...root.querySelectorAll('td.text')].filter(G.vis);for(const n of names){const td=tds.find(t=>t.innerText.trim()===n);if(td)return td.closest('table')||td;}return null;};
// tugmali xabar oynasi chiqsa (PP oynasidan tashqari) — uni yopib, xato beradi
G.failOnPopup=except=>{const x=G.dialogs().find(d=>d!==except&&!(/Постпроцессор/.test(d.innerText)&&d.querySelector('td.num'))&&d.innerText.trim()&&[...d.querySelectorAll('td.text')].some(G.vis));
  if(x){const m=x.innerText.trim().replace(/\s+/g,' ').slice(0,250);const b=G.btn(x,['Отмена','Нет','Закрыть','Ok','OK']);if(b)G.click(b);throw new Error('GibLab xabari: '+m);}};
G.wait=async(fn,ms,what,except)=>{const t=Date.now();while(Date.now()-t<ms){G.failOnPopup(except);let v;try{v=fn();}catch(e){}if(v)return v;await G.sleep(150);}throw new Error('Kutish vaqti tugadi: '+what);};
'''

CLOSE_PROJECT = r'''
for(const d of G.dialogs()){const b=G.btn(d,['Отмена','Закрыть']); if(b){G.click(b); await G.sleep(300);}}
if(location.hash==='#project'){
  const c=G.byTitle('Закрыть проект'); if(c) G.click(c);
  for(let i=0;i<40&&location.hash==='#project';i++){
    await G.sleep(250);
    for(const d of G.dialogs()){const b=G.btn(d,['Нет','Не сохранять']); if(b) G.click(b);}
  }
}
await G.until(()=>G.byTitle('Домой'),30000,'loyihalar ro\'yxati');
return {hash:location.hash};'''

OPEN_PROJECT = r'''
await G.until(()=>G.byTitle('Домой'),30000,'loyihalar ro\'yxati');
G.click(G.byTitle('Домой'));
for(const p of PATHS){
  const tr=await G.wait(()=>G.rowById(p),20000,'papka/fayl: '+p);
  G.dbl(G.cells(tr)[1]);
}
await G.wait(()=>location.hash==='#project'&&document.querySelector('td[title^="("]'),90000,'loyiha ochilishi');
await G.sleep(300);
const xnc=[...document.querySelectorAll('td[title="(XNC) Обработка"]')].filter(G.vis);
return {xnc:xnc.length};'''

PREPARE_PP = r'''
const td=[...document.querySelectorAll('td[title="(XNC) Обработка"]')].find(G.vis);
if(!td) throw new Error('XNC operatsiya topilmadi');
G.click(G.cells(td.parentElement)[2]||td);
const pp=await G.wait(()=>G.byTitle('Постпроцессор'),20000,'PP tugmasi');
G.click(pp);
const d=await G.wait(()=>G.ppDialog(),30000,'Postprotsessor oynasi');
const all=await G.wait(()=>G.byTitle('Выделить все',d),10000,'Выделить все tugmasi',d);
G.click(all); await G.sleep(300); G.failOnPopup(d);
const rows=[...d.querySelectorAll('td.num')].map(t=>t.parentElement);
const ops=rows.filter(tr=>/\bXNC\b/.test(tr.innerText));
const m=rows.find(tr=>!/\bXNC\b/.test(tr.innerText)&&G.cells(tr)[1]&&G.cells(tr)[1].innerText.trim()===MACHINE);
if(!m) throw new Error('Stanok topilmadi: '+MACHINE);
G.click(G.cells(m)[1]); await G.sleep(300); G.failOnPopup(d);
if(!/current-row|select-row/.test(m.className)) throw new Error('Stanokni tanlab bo\'lmadi: '+MACHINE);
const srcs=new Set(ops.map(tr=>{const i=G.cells(tr)[1].querySelector('img');return i?i.src:'';}));
return {ops:ops.length, uniform:srcs.size===1};'''

CLICK_OK = r'''
const d=G.ppDialog(); if(!d) throw new Error('Postprotsessor oynasi yopilib qolgan');
const ok=G.btn(d,['Ok','OK']); if(!ok) throw new Error('Ok tugmasi topilmadi');
G.click(ok); return 1;'''

STATUS = r'''
const d=G.ppDialog();
const pops=G.dialogs().filter(x=>x!==d&&x.innerText.trim()).map(x=>({text:x.innerText.trim().replace(/\s+/g,' ').slice(0,400),btns:[...x.querySelectorAll('td.text')].filter(G.vis).map(t=>t.innerText.trim())}));
return {pp:!!d, pops:pops};'''

CLICK_POPUP = r'''
const x=G.dialogs().find(x=>x.innerText.replace(/\s+/g,' ').includes(MATCH));
const b=x&&G.btn(x,NAMES); if(b){G.click(b); await G.sleep(300);} return {clicked:!!b};'''

CANCEL_PP = r'''
const d=G.ppDialog(); if(d){const b=G.btn(d,['Отмена']); if(b){G.click(b); await G.sleep(400);}} return 1;'''
