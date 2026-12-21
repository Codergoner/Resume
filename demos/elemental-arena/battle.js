import { CHARACTERS, STARTERS, cleanProgress, partnerFor, newBattle, performTurn } from './battle-engine.mjs';
const $=selector=>document.querySelector(selector);
let progress=cleanProgress({});
try{progress=cleanProgress(JSON.parse(localStorage.getItem('chetan-elemental-arena-v1')));}catch{/* Optional local progress. */}
let selected='sprout', battle=null, log=[];
function save(){try{localStorage.setItem('chetan-elemental-arena-v1',JSON.stringify(progress));}catch{/* Play still works. */}}
const portraitFor=character=>`portraits/${character.id}.webp`;
function renderRoster(){
  $('#roster').innerHTML=STARTERS.map(base=>{const c=partnerFor(base.id,progress[base.id]);return `<button class="roster-button ${base.id===selected?'selected':''}" data-partner="${base.id}" data-element="${c.type.toLowerCase()}" aria-pressed="${base.id===selected}" ${battle?.phase==='active'?'disabled':''}><img class="roster-portrait" src="${portraitFor(c)}" alt="" width="72" height="72"><span class="roster-meta"><strong>${c.name}</strong><small>${c.type} · ${progress[base.id]} wins</small></span><span class="roster-check" aria-hidden="true">${base.id===selected?'✓':''}</span></button>`;}).join('');
  const totalWins=Object.values(progress).reduce((a,b)=>a+b,0);
  $('#total-wins').textContent=`${totalWins} win${totalWins===1?'':'s'}`;
  const evolved=progress[selected]>=2;
  $('#evolution-name').textContent=evolved?'Partner evolved':'Evolution progress';
  $('#evolution-count').textContent=evolved?'Stage 2':`${progress[selected]} / 2 wins`;
  $('#evolution-meter').value=Math.min(2,progress[selected]);
  $('#evolution-hint').textContent=evolved?'Evolution unlocked. Upgraded stats apply to the next battle.':'Win twice with this partner to evolve it.';
}
function renderFighter(prefix,fighter){
  $('#'+prefix+'-name').textContent=fighter.name;
  const badge=$('#'+prefix+'-type');badge.textContent=fighter.type;badge.className='type-badge '+fighter.type.toLowerCase();
  $('#'+prefix+'-stats').textContent=`ATK ${fighter.attack} · DEF ${fighter.defense} · ${fighter.evolution?'BASE FORM':'EVOLVED'}`;
  $('#'+prefix+'-hp-label').textContent=`${fighter.hp} / ${fighter.maxHp}`;
  const hp=$('#'+prefix+'-hp');hp.max=fighter.maxHp;hp.value=fighter.hp;hp.classList.toggle('low',fighter.hp/fighter.maxHp<.3);
  const portrait=$('#'+prefix+'-art');
  const src=portraitFor(fighter);
  if(portrait.getAttribute('src')!==src)portrait.setAttribute('src',src);
  portrait.closest('.fighter').dataset.element=fighter.type.toLowerCase();
  $('#'+prefix+'-energy').textContent=`Energy ${fighter.energy} / 3`;
}
function render(){
  renderRoster();
  const shown=battle||newBattle(selected,progress[selected]);
  renderFighter('player',shown.player);renderFighter('opponent',shown.opponent);
  $('#arena').dataset.element=shown.player.type.toLowerCase();
  const active=battle?.phase==='active',ended=battle&&!active;
  $('#moves').hidden=!active;$('#start-controls').hidden=!!battle;$('#end-controls').hidden=!ended;$('#change-partner').hidden=!battle;
  $('#round-label').textContent=battle?`TURN ${battle.turn}`:'PRACTICE ARENA';
  $('#turn-count').textContent=`${shown.turn} TURNS`;
  $('#elemental-name').textContent=shown.player.move;
  $('[data-move="elemental"]').disabled=shown.player.energy<2;
  $('[data-move="heal"]').disabled=shown.heals<=0||shown.player.hp===shown.player.maxHp;
  $('#heal-count').textContent=`Heal 24 HP · ${shown.heals} use${shown.heals===1?'':'s'} left`;
  if(!battle){$('#arena-title').textContent='Ready when you are.';$('#status-label').textContent='MAKE YOUR MOVE';$('#battle-status').textContent=`${shown.player.name} is ready. Start a battle to take your first turn.`;}
  else if(active){$('#arena-title').textContent='Your turn. Make it count.';$('#status-label').textContent='BATTLE IN PROGRESS';}
  else if(battle.phase==='won'){$('#arena-title').textContent='Victory! Nicely played.';$('#status-label').textContent='BATTLE COMPLETE';$('#battle-status').textContent=progress[selected]===2?`${battle.player.name} won. Evolution unlocked for your next battle!`:`${battle.player.name} won! Your progress has been updated.`;}
  else{$('#arena-title').textContent='A lesson for the next round.';$('#status-label').textContent='BATTLE COMPLETE';$('#battle-status').textContent='Your partner fainted. Start another battle with full HP and try a different move sequence.';}
  $('#log').replaceChildren();
  if(!log.length){const li=document.createElement('li');li.className='log-empty';li.textContent='Your battle story will appear here.';$('#log').append(li);}
  log.slice().reverse().slice(0,14).forEach(message=>{const li=document.createElement('li');li.textContent=message;$('#log').append(li);});
}
function flashImpact(prefix){
  const portrait=$('#'+prefix+'-art');
  if(typeof portrait.animate==='function')portrait.animate([{transform:'translateX(0)',filter:'brightness(1)'},{transform:'translateX(5px)',filter:'brightness(1.35)'},{transform:'translateX(-4px)'},{transform:'translateX(0)',filter:'brightness(1)'}],{duration:260,easing:'ease-out'});
}
function start(){battle=newBattle(selected,progress[selected]);log=[`${battle.player.name} faces ${battle.opponent.name}. Battle begins!`];$('#battle-status').textContent='Choose a move below. Strike builds energy; elemental moves use type advantages.';render();$('[data-move="strike"]').focus();}
$('#start-battle').addEventListener('click',start);$('#next-battle').addEventListener('click',start);
$('#change-partner').addEventListener('click',()=>{battle=null;log=[];render();$(`[data-partner="${selected}"]`).focus();});
$('#roster').addEventListener('click',event=>{const button=event.target.closest('[data-partner]');if(!button||battle?.phase==='active')return;selected=button.dataset.partner;battle=null;log=[];render();$(`[data-partner="${selected}"]`).focus();});
document.querySelectorAll('[data-move]').forEach(button=>button.addEventListener('click',()=>{
  if(!battle||battle.phase!=='active')return;
  const result=performTurn(battle,button.dataset.move);
  if(result.error){$('#battle-status').textContent=result.error;return;}
  const previous=battle;
  battle=result.state;log.push(...battle.messages.map(message=>`Turn ${battle.turn}: ${message}`));
  $('#battle-status').textContent=battle.messages.join(' ');
  if(battle.phase==='won'){progress[selected]=Math.min(999,progress[selected]+1);save();}
  render();
  if(!window.matchMedia('(prefers-reduced-motion: reduce)').matches){
    if(battle.player.hp<previous.player.hp)flashImpact('player');
    if(battle.opponent.hp<previous.opponent.hp)flashImpact('opponent');
  }
  if(battle.phase!=='active')$('#next-battle').focus();
  else if(button.disabled)$('[data-move="strike"]').focus();
}));
$('#character-data').innerHTML=CHARACTERS.map(c=>`<tr><td>${c.name}</td><td>${c.type}</td><td>${c.hp}</td><td>${c.attack}</td><td>${c.defense}</td><td>${c.evolution?CHARACTERS.find(p=>p.id===c.evolution).name:'Final demo stage'}</td></tr>`).join('');
render();
