// Original demo stats. This module has no DOM or database dependency.
export const CHARACTERS = Object.freeze([
  {id:'sprout',name:'Sprout',type:'Grass',hp:94,attack:20,defense:12,evolution:'grove',move:'Vine Burst'},
  {id:'ember',name:'Ember',type:'Fire',hp:88,attack:23,defense:10,evolution:'flare',move:'Ember Burst'},
  {id:'ripple',name:'Ripple',type:'Water',hp:100,attack:18,defense:15,evolution:'surge',move:'Water Pulse'},
  {id:'grove',name:'Grove',type:'Grass',hp:115,attack:27,defense:17,evolution:null,move:'Vine Burst'},
  {id:'flare',name:'Flare',type:'Fire',hp:109,attack:30,defense:15,evolution:null,move:'Ember Burst'},
  {id:'surge',name:'Surge',type:'Water',hp:121,attack:25,defense:20,evolution:null,move:'Water Pulse'}
]);
export const STARTERS = CHARACTERS.slice(0,3);
export function cleanProgress(input) {
  const result = {};
  STARTERS.forEach(c=>{const n=input?.[c.id];result[c.id]=Number.isSafeInteger(n)&&n>=0?Math.min(n,999):0;});
  return result;
}
export function partnerFor(id,wins=0) {
  const base = STARTERS.find(c=>c.id===id) || STARTERS[0];
  return wins>=2 ? CHARACTERS.find(c=>c.id===base.evolution) : base;
}
export function typeMultiplier(attacker,defender) {
  const beats = {Fire:'Grass',Grass:'Water',Water:'Fire'};
  return beats[attacker]===defender ? 1.5 : beats[defender]===attacker ? .75 : 1;
}
export function damage(attacker,defender,elemental=false,guard=false) {
  const base = Math.max(6,attacker.attack+(elemental?12:4)-Math.floor(defender.defense/2));
  return Math.max(1,Math.round(base*(elemental?typeMultiplier(attacker.type,defender.type):1)*(guard ? 0.5 : 1)));
}
export function newBattle(id,wins=0) {
  const index = Math.max(0,STARTERS.findIndex(c=>c.id===id));
  const opponentBase = STARTERS[(index+2+(wins%3))%3];
  const fighter = character => ({...character,maxHp:character.hp,energy:3});
  return { player:fighter(partnerFor(id,wins)),opponent:fighter(partnerFor(opponentBase.id,wins>=2?2:0)),turn:0,heals:2,phase:'active',messages:[] };
}
// A full turn resolves atomically: the player's move, then an opponent response if still alive.
export function performTurn(current,move) {
  if(current.phase!=='active') return {state:current,error:'The battle has ended.'};
  if(!['strike','elemental','guard','heal'].includes(move)) return {state:current,error:'Choose a valid move.'};
  if(move==='elemental'&&current.player.energy<2) return {state:current,error:'You need 2 energy for an elemental move.'};
  if(move==='heal'&&(current.heals<=0||current.player.hp>=current.player.maxHp)) return {state:current,error:'Recovery is unavailable.'};
  const state = structuredClone(current), player=state.player, opponent=state.opponent;
  state.turn++; state.messages=[];
  if(move==='heal') {
    const restored=Math.min(24,player.maxHp-player.hp);player.hp+=restored;state.heals--;
    state.messages.push(`${player.name} recovered ${restored} HP.`);
  } else if(move==='guard') {
    player.energy=Math.min(3,player.energy+1);
    state.messages.push(`${player.name} guarded and recharged 1 energy.`);
  } else {
    const elemental=move==='elemental', hit=damage(player,opponent,elemental);
    opponent.hp=Math.max(0,opponent.hp-hit);
    player.energy=elemental?player.energy-2:Math.min(3,player.energy+1);
    const multiplier=typeMultiplier(player.type,opponent.type);
    state.messages.push(`${player.name} used ${elemental?player.move:'Strike'} for ${hit} damage.${elemental?(multiplier>1?' Super effective!':multiplier<1?' Resisted.':''):''}`);
  }
  if(opponent.hp===0) {state.phase='won';state.messages.push(`${player.name} wins!`);return {state};}
  const special=state.turn%3===0&&opponent.energy>=2;
  const hit=damage(opponent,player,special,move==='guard');
  player.hp=Math.max(0,player.hp-hit);
  opponent.energy=special?opponent.energy-2:Math.min(3,opponent.energy+1);
  state.messages.push(`${opponent.name} used ${special?opponent.move:'Strike'} for ${hit} damage${move==='guard'?' (guarded)':''}.`);
  if(player.hp===0){state.phase='lost';state.messages.push(`${player.name} fainted. Try a new strategy.`);}
  return {state};
}
