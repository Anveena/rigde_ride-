// One set of sample race data across all three visual directions.
const riders = [
  {name:'林川',rank:'S 82',bike:'山隼',grade:'S 83',before:70,position:4,speed:68,power:78,place:3,points:45,weapon:'Fist',bottles:3},
  {name:'许岚',rank:'A 76',bike:'逐风',grade:'S 82',before:45,position:7,speed:57,power:36,place:6,points:20,weapon:'Bottle',bottles:3}
]
const peak = '<svg viewBox="0 0 86 40" fill="currentColor"><path d="M0 38 30 5 41 17 33 26 30 22 15 38ZM28 38 57 0 86 38 69 38 57 20 43 38Z"/></svg>'
const arrow = '<svg viewBox="0 0 36 20" fill="none" stroke="currentColor" stroke-width="2.3"><path d="M1 10H34 M24 1L34 10 24 19"/></svg>'
const check = '<svg viewBox="0 0 22 20" fill="none" stroke="currentColor" stroke-width="2.8"><path d="M2 10L8 16 20 3"/></svg>'
const logo = [
  '<div class="brand">'+peak+'<strong>RIDGE RIDE</strong><span>山地速降</span></div>',
  '<div class="brand">'+peak+'<strong>Ridge Ride</strong><span>山地速降</span></div>',
  '<div class="brand"><strong>RIDGE<br>RIDE<i></i></strong><span>山地速降</span></div>'
]
function options(items,active=0){
  return '<div class="choices">'+items.map((item,i)=>'<div class="choice '+(i===active?'chosen':'')+'"><b>'+item+'</b>'+arrow+'</div>').join('')+'</div>'
}
function menu(t,s){
  const choices = [['开始下山','设置','退出'],['单人','双人同屏'],['比赛模式','自由模式']]
  const hint = s===1?'等待第二位玩家加入':s===2?'Alpes　·　16 人竞速':''
  const heading = s?'<div class="crumb">'+peak+['','开始下山','双人同屏'][s]+'</div><div class="heading">'+['','选择人数','选择模式'][s]+'</div>':logo[t]
  return '<div class="front step'+s+'">'+heading+options(choices[s],s===1?1:0)+'<div class="hint">'+hint+'</div></div>'
}
function player(i){
  return '<span class="player">'+riders[i].name+'</span>'
}
function lineup(){
  return '<div class="lineup"><div class="raceTitle">Alpes　<span>比赛模式</span></div>'+
    riders.map((r,i)=>'<div class="seat p'+i+'"><div class="standing">'+player(i)+' 本图积分　<b>'+r.before+' / 100</b></div>'+
    '<div class="spec"><div>'+r.name+' <em>'+r.rank+'</em> <span>／</span> '+r.bike+' <em>'+r.grade+'</em></div><div class="ready">'+check+'已就绪</div></div></div>').join('')+
    '<div class="start">发车</div></div>'
}
// Both views use the same mountain. The camera follows the rider's side of the fork.
function trailMap(i){
  const [x,y,bearing]=i?[82,87,-21]:[42,73,26]
  const contours=Array.from({length:9},(_,j)=>
    '<path transform="translate(0 '+(j*14-14)+')" d="M-60 25Q-5 -23 37 7T109 9T200 -8"/>').join('')
  const tracks='M57 140C60 111 18 111 42 73S32 53 51 36Q59 30 60 20 M57 140C53 114 95 124 82 87S114 58 77 44Q60 42 60 20'
  return '<div class="minimap"><svg viewBox="0 0 128 128" fill="none" aria-label="Alpes小地图">'+
    '<g transform="translate('+(64-x)+' '+(84-y)+')">'+
      '<g stroke="#ffffff" stroke-opacity=".19" stroke-width=".85">'+contours+'</g>'+
      '<path d="M57 140Q76 109 60 88T51 36 M36 88Q59 76 82 87 M58 63Q68 45 91 62" stroke="#fffc" stroke-width="1.6" stroke-dasharray="4 2"/>'+
      '<path d="'+tracks+'" stroke="#10161888" stroke-width="5"/><path d="'+tracks+'" stroke="#ffffffed" stroke-width="2.6"/>'+
      '<g fill="white" stroke="#182128" stroke-width="1.2"><circle cx="49" cy="38" r="2.65"/><circle cx="81" cy="46" r="2.65"/><circle cx="59" cy="85" r="2.65"/></g>'+
      '<g transform="translate(60 20)"><circle r="9" fill="#161918"/><path fill="white" d="M-5 6V-5H6V3H-4V6Z"/><path fill="#171a1b" d="M-4-5H1V-1H-4ZM1-1H6V3H1Z"/></g>'+
    '</g><path transform="translate(64 84) rotate('+bearing+')" d="M0-11 8 8 0 4-8 8Z" fill="#dcff31" stroke="#14191c" stroke-width="1.8" stroke-linejoin="round"/></svg></div>'
}
const icons = {Fist:'拳头', Kick:'踢腿', Bat:'棒球棍', Bottle:'酒瓶'}
const iconPath = id => '../../../Assets/UI/Combat/Source/'+id+'.svg'
const unlimited = '<svg class="infinity" viewBox="0 0 40 24" fill="none" aria-hidden="true"><path d="M20 12C24 6 26 4 30 4A8 8 0 1 1 30 20C22 20 18 4 10 4A8 8 0 1 0 10 20C14 20 16 18 20 12Z" stroke="currentColor" stroke-width="4.3"/></svg>'
function remaining(r){
  return r.weapon==='Bottle'?'剩余 '+r.bottles+' 次':'不限次数'
}
function loadout(r){
  const limited=r.weapon==='Bottle'
  const count=limited?'<b><small>×</small>'+r.bottles+'</b>':unlimited
  return '<div class="loadout'+(limited && r.bottles===0?' depleted':'')+'" role="img" aria-label="'+icons[r.weapon]+'，'+remaining(r)+'">'+
    '<img class="symbol" src="'+iconPath(r.weapon)+'" alt=""><div class="uses">'+count+'</div></div>'
}
function speedDial(r){
  return '<div class="speed">'+
    '<svg class="power" viewBox="0 0 100 100" fill="none" stroke-width="6" role="meter" aria-label="力量" aria-valuemin="0" aria-valuemax="100" aria-valuenow="'+r.power+'">'+
    '<circle cx="50" cy="50" r="44" stroke="#52585b"/>'+
    '<circle class="energy" cx="50" cy="50" r="44" pathLength="100" stroke="currentColor" stroke-dasharray="'+r.power+' 100" transform="rotate(-90 50 50)"/></svg>'+
    '<strong>'+r.speed+'</strong><span>km/h</span></div>'
}
function racing(){
  return riders.map((r,i)=>'<div class="lane p'+i+'"><div class="stats">'+trailMap(i)+
    '<div class="place"><strong>'+r.position+'</strong><span>/ 16</span></div>'+
    '<div class="instruments">'+loadout(r)+speedDial(r)+'</div></div></div>').join('')
}
function results(t){
  return '<div class="results"><div class="crumb">'+peak+'Alpes　·　比赛结果</div>'+
    '<div class="heading">下一站已解锁</div><div class="score">'+
    riders.map((r,i)=>'<div class="entry p'+i+'">'+player(i)+'<div class="place"><strong>'+String(r.place).padStart(2,'0')+'</strong> 名</div><div class="earned">本场 <b>+'+r.points+'</b></div>'+
    '<div class="progress">累计　<b>'+(r.before+r.points)+'</b> / 100<div class="meter"><i style="width:'+r.before+'%"></i><i style="width:'+r.points+'%"></i></div></div></div>').join('')+
    '</div>'+options(['下一站','重赛本图','主菜单'])+'</div>'
}
function scene(t,s){
  const body = s<3?menu(t,s):s===3?lineup():s===4?racing():results(t)
  return '<div class="design '+(s===4?'rush':['mist','paper','rush'][t])+' s'+s+'">'+body+'</div>'
}
function screenArt(t,s){
  return '<div class="shot"><div class="frame">'+scene(t,s)+'</div></div>'
}

