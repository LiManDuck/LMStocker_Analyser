/* R2 仅对分钟已核验且收盘满足条件的样本分组。不看未来收益。 */
function shapeCases(data, minutes, limit, speed=data.rule.rise_minutes) {
  const exact=[], nearby=[], other=[];
  for (const row of data.rows) {
    const leg=row.legs.find(x=>x.start>=minutes && row.peak-x.start<=speed);
    if(!leg) {
      other.push({row,reason:row.peak<=minutes?'过早见顶':'未满足午后直拉'});
      continue;
    }
    const item={row,leg,width:100*(leg.hi-leg.lo)/row.cap};
    (100*(leg.hi-leg.lo)<=limit*row.cap?exact:nearby).push(item);
  }
  nearby.sort((a,b)=>a.width-b.width || b.row.date.localeCompare(a.row.date));
  return {exact, nearby, other};
}

function shapeStats(items, day) {
  const results = items.map(x=>x.row.results[day-1]).filter(x=>Number.isFinite(x?.net));
  const vals = results.map(x=>x.net).sort((a,b)=>a-b), n=vals.length;
  const wins = vals.filter(x=>x>0).length;
  const avg = a=>a.length?a.reduce((s,v)=>s+v,0)/a.length:null;
  return {n, wins, win:n?100*wins/n:null, mean:avg(vals),
    median:n?(vals[Math.floor((n-1)/2)]+vals[Math.floor(n/2)])/2:null,
    excess:avg(results.filter(x=>Number.isFinite(x.bench)).map(x=>x.net-x.bench))};
}

// 价格走势以确认日收盘为零点。缺失不能跳过，也不受模拟成交资格影响。
function shapePath(row) {
  const start=row.candles.findIndex(b=>b[0]===row.date);
  const path=[];
  if(start<0 || !(row.close>0))return path;
  for(const [date,,,,close] of row.candles.slice(start,start+21)) {
    if(!(close>0))break;
    path.push({date,close,change:100*(close-row.close)/row.close});
  }
  return path;
}

function shapeStock({row:r},version,horizon) {
  const bars=r.candles, dates=bars.map(b=>b[0]), i=dates.indexOf(r.date);
  const kline={dates,open:bars.map(b=>b[1]/100),high:bars.map(b=>b[2]/100),
    low:bars.map(b=>b[3]/100),close:bars.map(b=>b[4]/100),volume:bars.map(b=>b[5])};
  return {key:'shape_review',code:r.code,name:r.name||'名称缺失',day:r.date,version,kline,
    start:r.entry?dates[i+1]:null,exit_date:dates[i+horizon],
    values:{first:r.first}};
}

function renderShapeReview(root, data, {esc,ensureChart,pct,cls,expandChart}) {
  const {rule,stats:s}=data;
  let speed=rule.rise_minutes, minutes=rule.minutes, limit=rule.range_pct, horizon=5, group;
  const opened=new Map();
  let compare=false;
  const $=selector=>root.querySelector(selector);
  const time=t=>String(t).padStart(4,'0').replace(/(..)(..)/,'$1:$2');
  const price=v=>(v/100).toFixed(2);
  const pm=v=>v==null?'—':'<span class="'+cls(v)+'">'+pct(v)+'</span>';
  const buttons=(values,current,action,label)=>values.map(v=>
    '<button type="button" data-'+action+'="'+v+'" aria-pressed="'+(v===current)+'">'+label(v)+'</button>').join('');
  const horizons=[2,3,5,10];
  const choices=[2,2.5,3,3.5,4,5,6,8,9,10];
  const metric=(k,v,note)=>'<div><span>'+k+'</span><strong>'+v+'</strong><small>'+note+'</small></div>';
  const conflicts=Object.entries(s.issues).filter(([k])=>!['seal','verified','close_or_retreat'].includes(k))
    .reduce((a,[,v])=>a+v,0);
  root.innerHTML=`
    <div class="page-head"><div><h1>历史走势回顾</h1>
      <div class="sub">沪深主板 · 确认日 ${esc(data.start)} 至 ${esc(data.end)} · 独立历史样本</div></div></div>
    <div class="sr">
      <section class="sr-rule">
        <div class="sr-row"><h2><span class="sr-tag">${esc(data.version)}</span> 底部首板回封，次日午后直拉回落</h2>
          <button class="sr-reset" data-reset>恢复原始条件</button></div>
        <div class="sr-steps">
          <div><b>01　低位首板</b>前收在近 30 日价格区间下 30%，此前 5 日无收盘涨停。</div>
          <div><b>02　一次炸板后回封</b>首板日先封住涨停，打开一次后重新封住，涨停收盘。</div>
          <div><b>03　次日上午横盘，午后拉升回落</b>低开 2%～4%，整个上午横盘，下午才直拉。收涨 ≥3%，较最高涨幅回落 ≥1 个百分点，成交量超过首板日。</div>
        </div>
        <div class="sr-tools">
          <label>最早起涨 <select id="sr-length">${[120,150,180,210].map((v,i)=>'<option value="'+v+'">'+['13:00','13:30','14:00','14:30'][i]+'</option>').join('')}</select></label>
          <label>振幅上限 <select id="sr-limit">${choices.map(v=>'<option value="'+v+'">'+v+'%</option>').join('')}</select></label>
          <label>直拉至最高 <select id="sr-speed">${[5,10,15,30].map(v=>'<option value="'+v+'">'+v+' 分钟内</option>').join('')}</select></label>
          <span id="sr-explain"></span>
        </div>
        <details><summary>筛选过程与样本范围</summary>
          <div class="sr-funnel">${[['历史主板股',s.universe],['低位首板',s.bottom],['次日低开',s.gap],['触及 +3% 且放量',s.candidate],
              ['分钟核验通过',s.candidate-conflicts],['一次炸板回封',s.verified],['收涨及回落达标',s.finish]].map(([l,v])=>'<span>'+l+' <b>'+v.toLocaleString()+'</b></span>').join('')}</div>
          <p>第一项按股票计数，其余按相邻两交易日事件计数。剔除停牌、ST、价格不连续等窗口。首板前一日收盘在前 30 日最低价到最高价的底部 30%。普通主板按昨收 × 1.10 四舍五入到分估算涨停价。近五日以收盘涨停计。</p>
          <p>按有成交分钟的收盘价首次封板，之后最低价低于板价算打开，重新收在板价算回封。连续打开只记一次，分钟内多次开合无法分辨。两天都要求完整分钟时钟、日线开高低收一致、成交量偏差不超过 2%。缺片段 ${s.issues.missing||0} 组，价格冲突 ${s.issues.ohlc||0} 组，其他异常 ${conflicts-(s.issues.missing||0)-(s.issues.ohlc||0)} 组。</p>
          <p>从 09:30 到起涨前整段取最高与最低之差，除以首板涨停价。覆盖 09:30 到 11:30 和午后起涨前所有分钟，不截取其中最平的一段。紧接着的上行段从上一分钟收盘起算，首分钟上涨，至第一次触及全天最高，至少拉升 4 个百分点。途中按分钟收盘测得的最大回撤 ≤1 个百分点。用时只计交易分钟，午休不计，最高价所在分钟取最高价。多个分界合格时先取盘整振幅最小者，同宽选更短的拉升。</p>
          <p>涨幅均相对首板收盘价。收盘须达到其 103%，且最高价减收盘价至少为首板收盘价的 1%。例如首板收于 10 元，次日收在 10.30 元时，最高价至少为 10.40 元。次日全天成交股数须严格高于首板日。</p>
          <p>公开原价日线 a-share-data，分钟行情 neigezhu，交集截至 ${esc(data.end)}，后续日线截至 ${esc(data.pricesEnd)}。名称取本地名录，以代码为准。冻结样本不会随日报自动延长。未命中只代表可核验范围。</p>
        </details>
      </section>
      <section class="sr-results"></section>
      <section class="sr-list"></section>
      <div class="sr-cases"></div>
    </div>`;

  function refresh(resetGroup=true,resetCharts=resetGroup) {
    const {exact,nearby,other}=shapeCases(data,minutes,limit,speed);
    const original=speed===rule.rise_minutes && minutes===rule.minutes && limit===rule.range_pct;
    if (resetGroup) group=exact.length?'exact':nearby.length?'nearby':'other';
    const end=minutes===120?1300:data.times[minutes], stat=shapeStats(exact,horizon);
    $('#sr-length').value=minutes;
    $('#sr-speed').value=speed;
    $('#sr-limit').value=limit;
    $('#sr-explain').textContent='09:30 起横盘，最早 '+time(end)+' 直拉，途中回撤 ≤1 个百分点。';
    const next=choices.find(v=>v>limit && nearby.length && nearby[0].width<=v);
    $('.sr-results').innerHTML=`
      <div class="sr-row"><h2>${original?'原始条件回测':'调整条件回测'} <small>确认日为 T</small></h2>
        <div class="sr-buttons">${buttons(horizons,horizon,'horizon',v=>'T+'+v)}</div></div>
      <div class="sr-metrics">
        ${metric('符合条件',exact.length+' <i>组</i>',(exact.length+nearby.length)+' 组通过直拉时序检查')}
        ${metric('净收益为正',stat.n?stat.win.toFixed(2)+'%':'—',stat.n?stat.wins+' 胜 / '+stat.n+' 笔可计':'暂无可计样本')}
        ${metric('平均净收益',pm(stat.mean),'T+1 开盘至 T+'+horizon+' 收盘')}
        ${metric('净收益中位数',pm(stat.median),'扣除成本 '+rule.cost_pct+' 个百分点')}
        ${metric('平均超额',stat.excess==null?'—':pm(stat.excess).replace('%',''),'相对沪深 300 · 百分点')}
      </div>
      <div class="sr-hint">${exact.length ?
        '次日放量在收盘确认。买入次一交易日起可卖。当前期限未计 '+(exact.length-stat.n)+' 组。'+(stat.n<20?' 样本较少，仅作个案回顾。':'') :
        '当前条件下没有可核验的完整命中。'+(nearby.length?'最接近的振幅为 '+nearby[0].width.toFixed(2)+'%，下方仅作对照，不计入回测。':'未通过直拉时序的样本单列展示。')}
        ${!exact.length&&next?'<button data-relax="'+next+'">对照振幅 ≤ '+next+'%</button>':''}</div>
      <div class="sr-horizons sr-compare"><span>仅调整振幅</span>${[2,4,5,8,10].map(v=>{
        const count=shapeCases(data,minutes,v,speed).exact.length;
        return '<button data-relax="'+v+'" aria-pressed="'+(v===limit)+'">≤ '+v+'%　<b>'+count+' 组</b></button>';
      }).join('')}</div>
      ${exact.length?'<div class="sr-horizons">'+horizons.map(n=>{
        const st=shapeStats(exact,n);return '<button data-horizon="'+n+'" aria-pressed="'+(horizon===n)+'">T+'+n+' 平均 '+pm(st.mean)+' <small>'+st.n+' 笔</small></button>';
      }).join('')+'</div>':''}`;
    const items={exact,nearby,other}[group];
    const title={exact:original?'原始命中':'调整后命中',nearby:'振幅超限 · 对照',other:'时序不符 · 对照'}[group];
    const days=[1,3,5,10,20], paths=items.map(({row})=>shapePath(row));
    if(resetCharts) {
      opened.clear();
      if(items.length)opened.set(0,'daily');
    }
    const list=$('.sr-list');
    list.innerHTML=`
      <div class="sr-row"><h2>股票与后续走势</h2><div class="sr-buttons">${buttons(['exact','nearby','other'],group,'group',g=>({exact:'命中 '+exact.length,nearby:'振幅超限 '+nearby.length,other:'时序不符 '+other.length})[g])}</div></div>
      <p>${group==='exact'?'按确认日从近到远排列。':group==='other'?'最高点过早或拉升段不符合条件，以下仅作对照。':'按横盘振幅从小到大排列，以下仅作对照，未计入回测。'}</p>
      ${!items.length?'<p class="sr-none">当前分组暂无股票</p>':`
      <div class="sr-row sr-actions">
        <div><button class="btn" data-all="open">一键展开全部K线</button>
          <button class="btn" data-all="close">收起全部</button>
          <button class="btn" data-compare aria-pressed="${compare}">走势对比</button></div>
        <small>涨跌幅按确认日 T 收盘价计算，不扣费</small>
      </div>
      <div class="sr-scroll"><table><thead><tr>
        <th>股票</th><th>确认日 T</th><th>横盘振幅</th>${days.map(n=>`<th>T+${n}</th>`).join('')}
        <th>T+${horizon} 净收益</th><th>个股走势</th></tr></thead>
        <tbody>${items.map(({row:r,leg,width},i)=>`<tr data-idx="${i}">
        <td><button data-stock>${esc(r.name||r.code)}</button> <small>${r.name?r.code:''}</small></td>
        <td>${r.date}</td><td data-label="振幅">${leg?width.toFixed(2)+'%':'—'}</td>
        ${days.map(n=>`<td data-label="T+${n}">${pm(paths[i][n]?.change)}</td>`).join('')}
        <td class="sr-net" data-label="T+${horizon} 净收益">${pm(r.results[horizon-1]?.net)}</td>
        <td><button class="btn" data-toggle aria-controls="sr-case-${i}"></button>
        <button data-minutes>分时</button></td></tr>`).join('')}</tbody></table></div>
      <p>净收益按 T+1 开盘模拟买入，扣除 ${rule.cost_pct} 个百分点，最早 T+2 可卖。缺行情、除权、状态变化或无法成交的对应结果留空。</p>
      <div class="sr-path" hidden></div>`}`;
    const cases=$('.sr-cases');
    cases.innerHTML=items.map((_,i)=>`<section class="sr-case" id="sr-case-${i}" hidden></section>`).join('');
    function show(i,view,focus=false) {
      const panel=cases.children[i], tr=list.querySelector(`tr[data-idx="${i}"]`);
      const toggle=tr.querySelector('[data-toggle]');
      tr.classList.toggle('sr-current',!!view);
      toggle.setAttribute('aria-expanded',String(view==='daily'));
      toggle.textContent=view==='daily'?'收起K线':'展开K线';
      panel.hidden=!view;
      if(!view){opened.delete(i);panel.replaceChildren();return;}
      opened.set(i,view);
      const item=items[i],{row:r,width,leg,reason}=item;
      const pp=value=>(100*value/r.cap).toFixed(2);
      const plateau=leg?`09:30–${time(data.times[leg.start])}　${price(leg.lo)}～${price(leg.hi)} 元，振幅 <b>${width.toFixed(2)}%</b>${group==='nearby'?' <span class="sr-over">超出 '+(width-limit).toFixed(2)+' 个百分点</span>':''}`:'<b>'+reason+'</b>';
      panel.innerHTML=`
        <div class="sr-row"><h2><span class="sr-tag ${group!=='exact'?'sr-amber':''}">${title}</span>
          ${esc(r.name)} ${r.code} <small>${r.date} 确认</small></h2>
          <div class="sr-buttons">${buttons(['daily','minute'],view,'chart',v=>v==='minute'?'两日分时':'日 K 与后续')}<button data-fold>收起</button></div>
        </div>
        <p>前收区间位置 ${r.position.toFixed(1)}%　低开 ${pct(r.gap)}　${plateau}　次日量为首板的 ${r.volume.toFixed(2)} 倍</p>
        <div class="sr-phase">
          ${leg?'<span>直拉 <b>'+ (r.peak-leg.start)+' 分钟</b>　上涨 '+pp(leg.gain)+' 个百分点　途中回撤 '+pp(leg.draw)+' 个百分点</span>':''}
          <span>最高 ${pm(100*(r.high-r.cap)/r.cap)}　收盘 ${pm(100*(r.close-r.cap)/r.cap)}　回落 <b>${pp(r.high-r.close)} 个百分点</b></span>
        </div>
        <div class="${view==='daily'?'sr-daily':'sr-graphs'}"></div>
        <div class="sr-foot"><b>收盘涨跌 · T 收盘 ${price(r.close)} 元</b>
          ${days.map(n=>'<span>T+'+n+'　'+pm(paths[i][n]?.change)+'</span>').join('')}</div>
        <div class="sr-foot"><b>模拟净收益 · ${r.entry?'T+1 开盘 '+price(r.entry)+' 元':'未模拟买入'}</b>
          ${horizons.map(n=>'<span>T+'+n+'　'+pm(r.results[n-1]?.net)+'</span>').join('')}
          <small>${esc(r.results[horizon-1]?.reason||'')} ${group!=='exact'?'仅供对照':'计入条件样本'}</small></div>`;
      if(view==='daily') panel.querySelector('.sr-daily').append(expandChart(shapeStock(item,data.version,horizon),{},'selection'));
      else shapeMinutes(panel.querySelector('.sr-graphs'),r,leg,ensureChart,time,price);
      panel.querySelector('.sr-buttons').onclick=e=>{
        const button=e.target.closest('button');
        if(!button)return;
        if(button.hasAttribute('data-fold')){show(i,null);toggle.focus();}
        else if(button.dataset.chart!==view)show(i,button.dataset.chart);
      };
      if(focus)panel.scrollIntoView({block:'start'});
    }
    function comparePaths() {
      const host=list.querySelector('.sr-path');
      host.hidden=!compare;
      list.querySelector('[data-compare]').setAttribute('aria-pressed',String(compare));
      if(compare)shapeCompare(host,items,paths,ensureChart,pct,price,esc);
      else host.replaceChildren();
    }
    if(items.length)comparePaths();
    items.forEach((_,i)=>show(i,opened.get(i)));
    list.onclick=e=>{
      const b=e.target.closest('button'),pick=e.target.closest('[data-idx]');
      if(b?.hasAttribute('data-compare')){compare=!compare;comparePaths();return;}
      if(b?.dataset.all) {
        items.forEach((_,i)=>show(i,b.dataset.all==='open'?'daily':null));
        return;
      }
      if(!pick)return;
      const i=+pick.dataset.idx;
      if(b?.hasAttribute('data-toggle')&&opened.get(i)==='daily')show(i,null);
      else show(i,b?.hasAttribute('data-minutes')?'minute':'daily',true);
    };
  }
  $('.sr').onclick=e=>{
    const b=e.target.closest('button'); if(!b)return;
    const d=b.dataset;
    if('reset' in d){speed=rule.rise_minutes;minutes=rule.minutes;limit=rule.range_pct;horizon=5;compare=false;refresh();}
    else if(d.relax){limit=+d.relax;refresh();}
    else if(d.horizon){horizon=+d.horizon;refresh(false);}
    else if(d.group){group=d.group;refresh(false,true);}
  };
  $('#sr-speed').onchange=e=>{speed=+e.target.value;refresh();};
  $('#sr-length').onchange=e=>{minutes=+e.target.value;refresh();};
  $('#sr-limit').onchange=e=>{limit=+e.target.value;refresh();};
  refresh();
}

function shapePlot(host, title, caption, bars, labels, price, {axis,series,marks}) {
  const box=document.createElement('div');
  box.innerHTML='<div class="sr-plot-title">'+title+'</div><div class="sr-legend">'+caption+'</div><div class="sr-canvas"></div>';
  host.append(box);
  const red='#c54553', green='#0a8a75', muted='#62778b';
  const vol=n=>n>=100000000?(n/100000000).toFixed(2)+' 亿股':(n/10000).toFixed(2)+' 万股';
  const option={
    animation:false,
    grid:[{left:53,right:15,top:16,bottom:95},{left:53,right:15,height:42,bottom:30}],
    axisPointer:{link:[{xAxisIndex:'all'}]},
    tooltip:{trigger:'axis',confine:true,backgroundColor:'#122337',borderWidth:0,textStyle:{color:'#fff',fontSize:12},
      formatter:ps=>{
        const i=ps[0]?.dataIndex, b=bars[i]; if(!b)return '';
        if(b.length===1)return labels[i]+'　缺行情';
        return labels[i]+(marks[i]?'　'+marks[i]:'')+'<br>开 '+price(b[1])+'　收 '+price(b[4])+
          '<br>高 '+price(b[2])+'　低 '+price(b[3])+'<br>成交 '+vol(b[5]);
      }},
    xAxis:[0,1].map(gridIndex=>({gridIndex,type:'category',data:labels,
      axisTick:{show:false},axisLine:{lineStyle:{color:'#dce6ea'}},
      axisLabel:{show:!!gridIndex,hideOverlap:true,fontSize:10,color:muted,
        formatter:v=>v.length>5?v.slice(5):v}})),
    yAxis:[{type:'value',scale:true,splitNumber:4,axisLabel:{color:muted,fontSize:10},splitLine:{lineStyle:{color:'#eaf0f3'}},...axis},
      {gridIndex:1,type:'value',splitLine:{show:false},axisLabel:{show:false},name:'量',nameLocation:'middle',
       nameRotate:0,nameGap:22,nameTextStyle:{fontSize:11,color:muted}}],
    series:[...series,{type:'bar',xAxisIndex:1,yAxisIndex:1,data:bars.map(b=>b.length===1?null:
        {value:b[5],itemStyle:{color:b[4]>=b[1]?red:green,opacity:.65}})}]
  };
  return [box.lastElementChild,option];
}

function shapeMinutes(host,r,leg,ensure,time,price) {
  const inks=['#2063ab','#d67716','#0a806f'], red='#c54553';
  r.minutes.forEach((bars,side)=>{
    const labels=bars.map(b=>time(b[0])), base=side?r.cap:r.candles[29][4];
    const rel=v=>100*(v/base-1);
    const lines=bars.map(b=>rel(b[4]));
    const points=side?[...(leg?[[bars[leg.start][0],4,'起涨前','#0a806f']]:[]),
      [bars[r.peak][0],2,'最高',red],[1500,4,'收盘','#965816']]:r.events.map((v,i)=>[v,i===1?3:4,['首封','炸板','回封'][i],inks[i]]);
    const marks={},dots=[],notes=[];
    for (const [t,col,desc,color] of points) {
      const i=labels.indexOf(time(t));
      if(i<0)continue;
      marks[i]=[marks[i],desc].filter(Boolean).join(' / ');
      notes.push('<span style="color:'+color+'">● '+desc+' '+time(t)+'</span>');
      dots.push({coord:[i,rel(bars[i][col])],itemStyle:{color,borderColor:'#fff',borderWidth:1.5}});
    }
    const bands=side?[
      ...(leg?[
        [{xAxis:0,itemStyle:{color:'rgba(22,138,121,.085)'}},{xAxis:leg.start}],
        [{xAxis:leg.start,itemStyle:{color:'rgba(213,69,86,.16)'}},{xAxis:r.peak}]
      ]:[]),
      [{xAxis:r.peak,itemStyle:{color:'rgba(219,144,40,.08)'}},{xAxis:bars.length-1}]
    ]:[];
    const level=side?3:rel(r.cap);
    const series=[{type:'line',name:'分钟收盘',data:lines,showSymbol:false,clip:true,
      lineStyle:{color:side?'#0f7d75':'#285a91',width:1.8},
      areaStyle:{color:side?'#0f7d75':'#285a91',opacity:.055},
      markLine:{silent:true,symbol:'none',lineStyle:{color:'#b45f35',type:'dashed',width:1},label:{show:false},data:[{yAxis:level}]},
      markArea:side?{silent:true,data:bands}:undefined,
      markPoint:{symbol:'circle',symbolSize:10,label:{show:false},data:dots}}];
    const all=[...lines,...dots.map(d=>d.coord[1]),level,...bars.map(b=>rel(b[3])),...bars.map(b=>rel(b[2]))];
    const axis={min:Math.floor(Math.min(...all)-.3),max:Math.ceil(Math.max(...all)+.3),
      axisLabel:{color:'#62778b',fontSize:10,formatter:v=>v+'%'}};
    const title=side?'次日 · 冲高回落　'+r.date:'首板 · 炸板回封　'+r.first;
    const today=r.candles[30+side];
    const report=side?'开盘 '+price(today[1])+'　最高 '+price(today[2])+'　收盘 '+price(today[4]):'涨停收盘 '+price(today[4]);
    const dailyNote='<span class="sr-volume">'+report+' 元　成交 '+(today[5]/10000).toFixed(2)+' 万股</span>';
    const [canvas,opt]=shapePlot(host,title,notes.join('')+dailyNote,bars,labels,price,{axis,series,marks});
    // 次日触价可能只出现在分钟最高价，用细线补出分钟高低范围。
    opt.series.unshift({type:'candlestick',data:bars.map(b=>[rel(b[1]),rel(b[4]),rel(b[3]),rel(b[2])]),
      itemStyle:{color:'#7995af',color0:'#7995af',borderColor:'#7995af',borderColor0:'#7995af',opacity:.29},barMaxWidth:1.5});
    const fmt=opt.tooltip.formatter;
    opt.tooltip.formatter=ps=>fmt(ps)+'<br>收盘相对昨收 '+lines[ps[0].dataIndex].toFixed(2)+'%';
    ensure(canvas,opt);
  });
}

function shapeCompare(host,items,paths,ensure,pct,price,esc) {
  host.innerHTML='<div class="sr-plot-title">确认后 20 个交易日 · 收盘累计涨跌幅</div><div class="sr-canvas"></div>';
  const names=items.map(({row:r})=>(r.name||r.code)+' · '+r.date);
  const labels=Array.from({length:21},(_,i)=>i?'T+'+i:'T');
  ensure(host.lastElementChild,{
    animation:false,color:['#2568ac','#b26508','#088272','#884aa7','#b44056','#556b2f','#576472'],
    legend:{type:'scroll',bottom:0,textStyle:{fontSize:11}},
    grid:{left:54,right:26,top:18,bottom:60},
    tooltip:{trigger:'axis',confine:true,textStyle:{fontSize:12},formatter:params=>{
      const i=params[0]?.dataIndex;
      return [labels[i],...params.map(p=>{
        const j=p.seriesIndex, point=paths[j][i], r=items[j].row;
        return p.marker+esc(r.name||r.code)+'　'+(point?point.date+'　'+price(point.close)+' 元　'+pct(point.change):'缺行情');
      })].join('<br>');
    }},
    xAxis:{type:'category',data:labels,boundaryGap:false,axisLine:{onZero:false},axisLabel:{hideOverlap:true}},
    yAxis:{type:'value',axisLabel:{formatter:'{value}%'},splitLine:{lineStyle:{color:'#e7edf2'}}},
    series:paths.map((path,j)=>({type:'line',name:names[j],showSymbol:false,
      data:labels.map((_,i)=>path[i]?.change??null),lineStyle:{width:2.2},
      markLine:{silent:true,symbol:'none',label:{show:false},lineStyle:{color:'#8393a3',width:1},data:[{yAxis:0}]}}))
  });
}
