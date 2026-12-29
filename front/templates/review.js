/* 日月轮动、逐日回放与按信号期分组的独立回测。 */
function createReview({rally,panorama,make,select,search,table,tr,metric,menuLink,pc,fmt,num,pct,esc,tags,winPct,fetchJson,unpack,routeHeader,inspect}) {
  const button=(text,action)=>{
    const b=make('button','btn',esc(text));
    b.onclick=action;
    return b;
  };
  function switcher(label,options,current,change) {
    const group=make('div','switcher');
    group.setAttribute('role','group');
    group.setAttribute('aria-label',label);
    for(const [key,label] of options) {
      const b=button(label,()=>{
        for(const el of group.children) el.setAttribute('aria-pressed',String(el===b));
        change(key);
      });
      b.setAttribute('aria-pressed',String(key===current));
      group.append(b);
    }
    return group;
  }
  const median=arr=>{
    arr=arr.slice().sort((a,b)=>a-b);
    const n=arr.length;
    return n?(arr[(n-1)>>1]+arr[n>>1])/2:null;
  };

  function rotation(root,data) {
    if(!data || !Object.keys(data).length) return;
    const panel=make('section','panel rotation','<div class="chart-title">板块轮动</div>');
    const bar=make('div','toolbar'), content=make('div'), note=make('p','caption');
    root.append(panel);
    panel.append(bar,content,note);
    const kinds=Object.entries({industry:'主板行业',concept:'概念指数'}).filter(([k])=>data[k]);
    let kind=kinds[0][0], mode='daily', focus=-1, rank=false, count=10;
    const query=search('搜索板块');
    const sort=select('轮动排序',[['rise','领涨'],['fall','领跌'],['advance','排名上升']],'rise');
    const reset=()=>{focus=-1;count=10;draw();};
    bar.append(switcher('板块口径',kinds,kind,x=>{kind=x;query.value='';reset();}),
      switcher('轮动周期',[['daily','近 20 日'],['monthly','近 12 月']],mode,x=>{mode=x;reset();}),
      switcher('热图数值',[['price','涨跌幅'],['rank','排名']],'price',x=>{rank=x==='rank';draw();}),sort,query);
    sort.onchange=query.oninput=()=>{count=10;draw();};
    function draw() {
      const series=data[kind], month=mode==='monthly';
      const {columns,rows}=series[mode];
      if(!columns.length) {content.textContent='暂无完整区间';note.textContent='';return;}
      if(focus<0) focus=columns.length-1;
      const col=columns[focus];
      const step=row=>row.cells[focus-1] && row.cells[focus]?row.cells[focus-1][1]-row.cells[focus][1]:null;
      const leaders=rows.filter(r=>r.cells[focus]).sort((a,b)=>a.cells[focus][1]-b.cells[focus][1]);
      const head=make('div','rotation-summary','<strong>'+esc(col.label)+(month?' · '+col.days+' 个交易日':'')+
        '</strong><span>上涨 '+col.up+' / '+col.n+'</span>'+
        leaders.slice(0,3).map(r=>'<span>'+esc(r.name)+' '+pc(r.cells[focus][0])+'</span>').join(''));
      const list=rows.filter(r=>r.name.includes(query.value.trim())&&(sort.value!=='advance'||step(r)!=null));
      list.sort((a,b)=>{
        const ar=a.cells[focus]?.[1],br=b.cells[focus]?.[1];
        if(!ar||!br) return Number(!ar)-Number(!br);
        return sort.value==='advance'?step(b)-step(a)||ar-br:sort.value==='fall'?br-ar:ar-br;
      });
      const matrix=make('div','tbl-wrap heat');
      const header=columns.map((c,j)=>'<th class="'+(j===focus?'active':'')+'"><button data-col="'+j+'" title="'+esc(c.label)+' · '+c.n+' 个板块">'+
        (month?c.label:c.label.slice(5))+(j===focus?' ↓':'')+'</button></th>').join('');
      function cell(c,r,j) {
        if(!c) return '<td class="missing">—</td>';
        const [value,place]=c;
        const strength=rank?1-2*(place-1)/Math.max(1,columns[j].n-1):value/(month?12:3);
        const color=strength>0?'195,47,68':'0,121,93';
        const bg='rgba('+color+','+(.03+Math.min(1,Math.abs(strength))*.28)+')';
        return '<td style="background:'+bg+'" class="'+(j===focus?'focus':'')+'"><button data-col="'+j+'" title="'+
          esc([r.name,columns[j].label,pct(value),'第 '+place+' / '+columns[j].n].join(' · '))+'">'+(rank?place:pct(value))+'</button></td>';
      }
      matrix.innerHTML='<table><thead><tr><th>板块 · 名次变化</th>'+header+'</tr></thead><tbody>'+
        list.slice(0,count).map(r=>{
          const n=step(r);
          return '<tr><td>'+esc(r.name)+' <small class="'+(n>0?'pos':'neg')+'">'+(n?(n>0?'↑':'↓')+Math.abs(n):'')+
            '</small></td>'+r.cells.map((c,j)=>cell(c,r,j)).join('')+'</tr>';
        }).join('')+'</tbody></table>';
      matrix.onclick=e=>{
        const el=e.target.closest('[data-col]');
        if(!el)return;
        focus=Number(el.dataset.col);
        draw();
      };
      const more=make('div','toolbar');
      if(list.length>count) more.append(button('再看 10 个',()=>{count+=10;draw();}));
      if(count>10) more.append(button('收起',()=>{count=10;draw();}));
      if(focus!==columns.length-1) more.append(button('回到最近一期',reset));
      more.append(make('span','caption',list.length?'点日期或色块按该期排序 · 箭头为较上期名次变化':'未找到可比较的板块'));
      note.textContent=(kind==='industry'?'前一交易日申万一级行业，主板有连续报价的股票等权，少于 5 只留空。':'同花顺概念指数，覆盖全市场，可用指数数量逐期变化。')+
        (month?'逐日复合，缺一天留空。末月统计至 '+series.as_of+'。':'截至 '+series.as_of+'。')+
        (rank?'红色靠前，绿色靠后。':'红涨绿跌，颜色越深幅度越大。');
      content.replaceChildren(head,matrix,more);
      matrix.scrollLeft=Math.max(0,matrix.querySelector('th.active').offsetLeft-matrix.clientWidth*.68);
    }
    draw();
  }

  async function payload(key,frame) {
    const base='data/'+key+'/';
    return frame.kind==='replay'?(await unpack(base+'replay.bin'))[frame.day]:
      fetchJson(base+(frame.kind||'history')+'/'+frame.day+'.json');
  }
  async function restore(key,row) {
    if(!row.kind || row.values) return row;
    const data=await payload(key,row);
    const stock=data?.stocks.find(s=>s.code===row.code);
    return {...stock,...row};
  }
  const source=f=>(tags[f.source]||'归档')+' · '+f.version;
  function stats(rows) {
    return [['榜首',1],['前三',3],['全部',Infinity]].map(([label,limit])=>{
      const values=rows.filter(r=>r.rank<=limit&&Number.isFinite(r.latest)).map(r=>r.latest);
      const n=values.length,positive=values.filter(v=>v>0).length;
      return metric(label+' · 收红 '+positive+' / '+n,n?num(winPct(positive,n))+'% <small>中位 '+pc(median(values))+'</small>':'—');
    }).join('');
  }

  async function history(meta) {
    const root=routeHeader(meta,'history');
    const original=await fetchJson('data/'+meta.name+'/tracking.json');
    if(!original.frames?.some(f=>f.primary)){root.append(make('div','empty','暂无选股记录'));return;}
    let data,all,frames;
    const seals=sealFilter(select);
    const judge=select('分时历史榜',[['day','当天强度'],['rolling','近三日强度']],'day');
    const requested=location.hash.split('/')[3];
    let day=requested;
    const active=make('input');active.type='checkbox';
    const label=make('label','caption');label.append(active,' 跳过空选日');
    const bar=make('div','toolbar'),strip=make('div','day-strip'),body=make('div');
    const opening=meta.name==='weak_to_strong';
    const notice='最近刷新 '+esc(original.day)+'，更早记录以逐行更新日为准'+(opening?'，按当天开盘至各期收盘跟踪。当天浮盈不可卖出。':'，按信号收盘至后续收盘跟踪。信号当日不可买入。')+' 未扣费。';
    rally.control(meta,root,refresh);
    root.append(bar,strip,make('p','caption',notice+' 缺报价或未到期留空。回放为事后计算。'),body);
    const earlier=button('← 前一日',()=>choose(-1)), later=button('后一日 →',()=>choose(1));
    const days=()=>frames.filter(f=>!active.checked||f.count);
    function choose(delta) {
      const list=days();
      day=list[list.findIndex(f=>f.day===day)-delta]?.day||day;
      draw();
    }
    function refresh(){
      data=rally.tracking(meta,original);
      all=data.frames;
      frames=all.filter(f=>f.primary);
      active.disabled=!frames.some(f=>f.count);
      if(active.disabled)active.checked=false;
      draw();
    }
    active.onchange=draw;
    function draw() {
      const list=days();
      if(!list.some(f=>f.day===day)) day=list[0].day;
      const pos=list.findIndex(f=>f.day===day);
      earlier.disabled=pos===list.length-1;later.disabled=!pos;
      const date=select('历史选股日',list.map(f=>[f.day,f.day+' · '+f.count+' 只 · '+f.version]),day);
      date.onchange=()=>{day=date.value;draw();};
      const options=all.filter(f=>f.day===day);
      const kind=select('记录来源',options.map(f=>[f.kind,source(f)+(f.primary?'':' · 对照')]),options[0].kind);
      kind.onchange=()=>show(options.find(f=>f.kind===kind.value));
      bar.replaceChildren(earlier,date,later,kind,label);
      const start=Math.max(0,Math.min(list.length-10,pos-4));
      strip.replaceChildren(...list.slice(start,start+10).reverse().map(f=>{
        const b=button('',()=>{day=f.day;draw();});
        b.innerHTML=f.day.slice(5)+'<b>'+f.count+' 只</b>';
        if(day===f.day)b.classList.add('active');
        return b;
      }));
      show(options[0]);
    }
    function show(f) {
      window.history.replaceState(null,'','#/'+meta.name+'/history/'+day);
      let rows=data.rows.filter(r=>r.kind===f.kind&&r.day===day);
      const dual=rows.some(r=>r.day_rank||r.rolling_rank);
      const mode=judge.value;
      if(dual)rows=rows.filter(r=>r[mode+'_rank']&&(!seals.value||r['board_'+seals.value])).map(r=>({...r,rank:r[mode+'_rank'],score:r[mode+'_score']})).sort((a,b)=>a.rank-b.rank);
      judge.hidden=seals.hidden=!dual;
      seals.onchange=()=>show(f);
      judge.onchange=()=>show(f);
      const panel=make('section','panel','<div class="chart-title">'+esc(day)+'　'+esc(source(f))+' · '+rows.length+' 只</div>');
      panel.append(judge,seals,make('p','caption',f.source==='frozen'?'按冻结研究中该版的当日原排名，最多保留前十。只更新后续行情。':
        f.kind==='auction_replay'?'事后模拟。使用当日开盘价和 09:30 首笔量代理，缺少 09:25 原始快照。':
        f.source==='auction_live'?'竞价任务记录。开盘后补跑使用 09:30 首笔量代理，具体量源见当日选股说明。':
        f.coverage!=null?'分钟覆盖 '+f.coverage+' / '+f.universe+' 只。点击股票查看急拉时点、分时黄线与后续 K 线。':
        f.kind==='replay'?'使用该版本回放历史交易日，保留当时可用的价格与排名。':'保留原选股日的版本与排名。'));
      panel.append(make('div','',table(['排名','股票','得分',...(f.coverage!=null?['最强急拉段']:[]),...(opening?['信号开盘','当日浮盈']:[]),'信号收盘','更新至','最新收盘','截至该日','1 日','3 日','5 日','10 日','20 日'],
        rows.map((r,i)=>tr([r.rank,'<button class="stock-link" data-i="'+i+'">'+esc(r.name)+' '+esc(r.code)+' ↗</button>'+rally.badge(meta,r.day,r.code),fmt(r.score),
          ...(f.coverage!=null?[esc(r.detail||'—')]:[]),...(opening?[fmt(r.signal_open),pc(r.session)]:[]),fmt(r.signal_close),esc(r.as_of||data.day),fmt(r.current_close),...[ 'latest',1,3,5,10,20].map(k=>pc(r[k]))])),'当天没有入选股票')));
      panel.onclick=e=>{const b=e.target.closest('[data-i]');if(b)inspect(rows[b.dataset.i],null);};
      const aggregation=make('div');
      body.replaceChildren(...(rows.length?[make('div','cards',stats(rows))]:[]),panel,aggregation);
      panorama.history(aggregation,meta,day,data).catch(()=>{aggregation.textContent='概念快照暂不可用';});
    }
    if(root.isConnected)refresh();
  }

  function directory(root,site) {
    const section=make('section','panel study-directory','<div class="chart-title">各策略回测</div>');
    if(site.tiger)section.append(make('div','study-links','<div>'+menuLink('tiger','Tiger 策略 · 合并总回测')+'<small>60 日分布</small></div>'));
    const list=site.strategies.filter(s=>s.study);
    for(const group of new Set(list.map(s=>s.reference||'主策略'))){
      const items=list.filter(s=>(s.reference||'主策略')===group);
      const box=make(group==='主策略'?'div':'details','strategy-set');
      if(group!=='主策略')box.append(make('summary','',esc(group)+' · '+items.length+' 项参考策略'));
      box.append(make('div','study-links',items.map(s=>'<div>'+menuLink(s.name,s.display,'study')+
        (s.tracking?menuLink(s.name,'历史 '+s.history_total+' 日','history'):'')+'</div>').join('')));
      section.append(box);
    }
    root.append(section);
  }

  // 按原排名截取，再统计已到期结果。仅使用当前版本、当前样本段的逐笔明细。
  function report(host,meta,rows,run,tag,horizon,short=false) {
    const label=short?'三日触板与退出':horizon+' 日观察';
    const title=make('div','chart-title',esc(meta.display)+'　'+esc(tag)+' · '+label);
    const bar=make('div','toolbar'), body=make('div'), trades=make('div','period-trades');
    const scope=select('分期排名',[['1','每日榜首'],['3','每日前三'],['10','每日前十']],'3');
    let grain=7, page=0;
    bar.append(switcher('回测粒度',[[7,'月度'],[10,'逐日'],[4,'年度']],grain,x=>{grain=x;page=0;draw();}),scope,
      make('span','caption','按信号日分组，点击时段查看逐笔结果'));
    scope.onchange=()=>{page=0;draw();};
    host.replaceChildren(title,bar,body,trades);
    const result=r=>short?r.exit?.net:r[horizon]?.[1];
    function draw() {
      const periods=new Map();
      for(const r of rows) {
        if(r.rank>Number(scope.value))continue;
        const key=r.day.slice(0,grain);
        if(!periods.has(key)) periods.set(key,[]);
        periods.get(key).push(r);
      }
      const labels=[...periods.keys()].sort().reverse();
      const visible=labels.slice(page*8,page*8+8);
      const summary=visible.map((key,i)=>{
        const group=periods.get(key);
        const complete=group.filter(r=>Number.isFinite(result(r)));
        const outcomes=complete.map(result);
        const wins=outcomes.filter(v=>v>0).length;
        const shape=group.filter(r=>r.first_hit!=null);
        const ratio=(n,d)=>d?num(winPct(n,d))+'%':'—';
        const rate=complete.length?winPct(wins,complete.length):0;
        const meter='<span class="mini-rate" style="--ratio:'+rate+'%">'+ratio(wins,complete.length)+'</span>';
        const hit=field=>ratio(shape.filter(r=>r[field]>0).length,shape.length);
        return tr(['<button class="stock-link" data-period="'+i+'">'+key+' ↗</button>',new Set(group.map(r=>r.day)).size,group.length,
          ...(short?[shape.length,hit('first_hit'),hit('seal')]:[]),complete.length,wins,meter,pc(median(outcomes)),
          pc(outcomes.length?Math.min(...outcomes):null),pc(outcomes.length?Math.max(...outcomes):null)]);
      });
      const prev=button('上一页',()=>{page--;draw();}), next=button('下一页',()=>{page++;draw();});
      prev.disabled=page===0;next.disabled=(page+1)*8>=labels.length;
      const nav=make('div','toolbar pager');
      nav.append(make('span','caption','有效样本按笔统计，少于 30 个信号日谨慎解读。'+(short?'触板以完整三日为准，净胜率只计已退出。':'期末收益扣除往返成本。')));
      if(labels.length>8)nav.append(prev,next);
      body.replaceChildren(make('div','',table(['信号期','信号日','入选',...(short?['三日完整','触板率','封板率']:[]),
        short?'已退出':'有效','盈利','净胜率','净中位数','最差','最佳'],summary,'该区间没有对应信号')),nav);
      trades.replaceChildren();
      body.onclick=e=>{
        const b=e.target.closest('[data-period]');
        if(!b)return;
        const period=visible[b.dataset.period], list=periods.get(period);
        const close=button('收起明细',()=>trades.replaceChildren());
        const header=make('div','toolbar','<strong>'+period+' · '+list.length+' 笔</strong>');
        header.append(close);
        const tab=make('div','',table(['日期','股票','排名','得分',meta.entry_rule==='same_open'?'当日开盘':'次日开盘','观察至 / 状态','净收益'],
          list.map((r,i)=>tr([r.day,'<button class="stock-link" data-i="'+i+'">'+esc(r.name)+' '+esc(r.code)+' ↗</button>',r.rank,fmt(r.score),
            r.start?fmt(r.price):'—',esc((short?r.exit?.date:r[horizon]?.[0])||r.status||'—'),pc(result(r))]))));
        tab.onclick=e=>{const btn=e.target.closest('[data-i]');if(btn)inspect(list[btn.dataset.i],run);};
        trades.replaceChildren(header,tab);
        trades.scrollIntoView({block:'nearest'});
      };
    }
    draw();
  }
  return {rotation,history,restore,directory,report,stats};
}
