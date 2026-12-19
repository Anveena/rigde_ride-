// Each label points at a live text or control. Coordinates use hundredths of the artboard width.
function notesFor(t,s){
  const paper=t===1
  const out=[]
  const note=(selector,x,y,text,side='right')=>out.push({selector,x,y,text,side})
  const option=(i,...rest)=>note('.choice:nth-child('+i+')',...rest)
  if(s<=2){
    const labels=[
      ['开始下山 · 进入人数选择','设置 · 打开设置页','退出 · 离开游戏'],
      ['单人 · 独享全屏','双人同屏 · 左右分屏'],
      ['比赛模式 · 按名次积分','自由模式 · 直接选图']
    ][s]
    const selected=s===1?2:1
    if(paper){
      note(s?'.heading':'.brand strong',83,9,s?['','标题 · 选择人数','标题 · 选择模式'][s]:'游戏标题 · 山地速降')
      if(s===0){
        option(1,21,28,labels[0],'left')
        option(2,52,32,labels[1],'bottom')
        option(3,79,28,labels[2])
      }else{
        option(1,20,21,labels[0],'left')
        option(2,81,21,labels[1])
        note('.hint',50,33,s===1?'第二位玩家连接状态':'当前地图 · 参赛人数','bottom')
        note('.crumb',23,8,s===1?'上级菜单 · 开始下山':'人数 · 双人同屏','left')
      }
    }else{
      note(s?'.heading':'.brand strong',51,17,s?['','标题 · 选择人数','标题 · 选择模式'][s]:'游戏标题 · 山地速降')
      if(s)note('.crumb',41,9,s===1?'上级菜单 · 开始下山':'人数 · 双人同屏')
      const y=s?[25,33]:[28,35,42]
      labels.forEach((label,i)=>option(i+1,46,y[i],label))
      if(s)note('.hint',46,42,s===1?'第二位玩家连接状态':'当前地图 · 参赛人数')
    }
    out.find(n=>n.selector==='.choice:nth-child('+selected+')').active=true
  }
  if(s===3){
    note('.raceTitle',50,10,'地图 · 比赛模式','bottom')
    for(let i=0;i<2;i++){
      const id='.seat.p'+i
      const x=i?86:14
      note(id+' .standing',x,10,riders[i].name+' · 积分 / 晋级线','bottom')
      note(id+' .spec em:first-of-type',i*50+14,39.5,'骑手评级','top')
      note(id+' .spec em:last-of-type',i*50+36,42,'车辆评级','top')
      note(id+' .ready',i?90:10,52.7,'已就绪',i?'right':'left')
    }
    note('.start',50,37,'两人就绪后发车','top')
  }
  if(s===4){
    for(let i=0;i<2;i++){
      const id='.lane.p'+i+' ',x=50*i
      const r=riders[i]
      note(id+'.place',19+x,6,'第 '+r.position+' 名 / 16 人')
      note(id+'.loadout',19+x,49,'当前武器 · '+remaining(r),'left')
      note(id+'.minimap',40+x,17,'位置 · 岔路 · 终点','bottom')
      note(id+'.speed',41+x,39,'外环力量 '+r.power+'%','top')
      note(id+'.speed strong',25+x,43,'时速 '+r.speed+' 公里','top')
    }
  }
  if(s===5){
    if(paper){
      note('.heading',81,9,'晋级结果 · 已解锁')
      note('.entry.p0',13,16,'林川 第 3 名 · +45 分','left')
      note('.entry.p1',13,22,'许岚 第 6 名 · +20 分','left')
      note('.entry.p0 .progress',87,17,'累计 115 · 已达标')
      note('.entry.p1 .progress',87,23,'累计 65 · 差 35 分')
    }else{
      note('.heading',54,12,'晋级结果 · 已解锁')
      note('.entry.p0',66,26,'林川 第 3 名 · +45 分 · 已达标')
      note('.entry.p1',66,33.5,'许岚 第 6 名 · +20 分 · 差 35 分')
      note('.entry.p0 .progress b',55,19,'累计积分 / 晋级线','top')
    }
    const y=paper?35:46.8
    option(1,paper?28:11.5,y,'下一站 · 进入新地图','bottom')
    option(2,paper?50:32,y,'重赛本图 · 保留积分','bottom')
    option(3,paper?72:53,y,'主菜单 · 返回首页','bottom')
    out.find(n=>n.selector==='.choice:nth-child(1)').active=true
  }
  return out
}
function drawLabels(frame){
  const art=frame.querySelector('.design')
  const box=art.getBoundingClientRect()
  if(!box.width)return
  const t=['mist','paper','rush'].findIndex(c=>art.classList.contains(c))
  const s=Number(art.className.match(/\bs(\d+)\b/)[1])
  const scale=100/box.width
  const data=notesFor(t,s)
  let layer=frame.querySelector('.labels')
  if(!layer){
    layer=document.createElement('div')
    layer.className='labels'
    frame.append(layer)
  }
  layer.innerHTML=data.map(n=>'<span class="'+(n.active?'focusTag':'')+'" style="left:'+n.x+'%;top:'+n.y+'cqw">'+(n.active?'<b>选中</b>':'')+n.text+'</span>').join('')
  const paths=data.map(({selector,side,x,y},i)=>{
    const target=art.querySelector(selector).getBoundingClientRect()
    const tag=layer.children[i].getBoundingClientRect()
    const vertical=side==='top'||side==='bottom'
    const dir=(side==='left'||side==='top')?-1:1
    const ax=(target.left-box.left+target.width/2)*scale
    const ay=(target.top-box.top+target.height/2)*scale
    const px=vertical?ax:ax+dir*(target.width*scale/2+.58)
    const py=vertical?ay+dir*(target.height*scale/2+.43):ay
    const ex=vertical?x:x-dir*tag.width*scale/2
    const ey=vertical?y-dir*tag.height*scale/2:y
    return '<path d="M'+px+' '+py+' L'+ex+' '+ey+'"/><circle cx="'+px+'" cy="'+py+'" r=".29"/>'
  })
  layer.insertAdjacentHTML('afterbegin','<svg viewBox="0 0 100 56.25" aria-hidden="true">'+paths.join('')+'</svg>')
}
const labelObserver=new ResizeObserver(entries=>entries.forEach(entry=>drawLabels(entry.target)))
function watchLabels(frame){
  if(!frame.querySelector('.design'))return
  labelObserver.observe(frame)
  drawLabels(frame)
}





