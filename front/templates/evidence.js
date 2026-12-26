/* 只使用冻结参数与实际观察。单因子重跑、版本比较和样本内分组分开呈现。 */
function createEvidence({make,select,table,tr,esc,num,pc,ensureChart}) {
  const ratio=(v,n)=>n?100*v/n:null;
  const percent=v=>Number.isFinite(v)?num(v)+'%':'—';
  const numbers=(rows,field)=>rows.map(r=>r[field]).filter(Number.isFinite);
  const mean=a=>a.length?a.reduce((s,x)=>s+x,0)/a.length:null;
  const quantile=(a,p)=>{
    if(!a.length)return null;
    const x=(a.length-1)*p,i=Math.floor(x);
    return a[i]+(a[Math.ceil(x)]-a[i])*(x-i);
  };
  function metrics(rows) {
    const mature=rows.filter(r=>r.win!=null),net=numbers(mature,'net').sort((a,b)=>a-b);
    const wins=mature.filter(r=>r.win).length;
    return {signals:rows.length,days:new Set(mature.map(r=>r.day)).size,n:mature.length,wins,win:ratio(wins,mature.length),
      positive_rate:ratio(net.filter(x=>x>0).length,net.length),returns:net.length,median:quantile(net,.5),
      tail:quantile(net,.1),mean:mean(net),excess:mean(numbers(mature,'excess'))};
  }
  function flatten(obj,prefix='',target={}) {
    for(const [key,value] of Object.entries(obj||{})){
      const path=prefix?prefix+'.'+key:key;
      if(value&&typeof value==='object'&&!Array.isArray(value))flatten(value,path,target);
      else target[path]=value;
    }
    return target;
  }
  function pretty(value) {
    if(value===undefined)return '未记录';
    if(value===null)return '关闭 · null';
    if(value===false)return '否 · false';
    if(value===true)return '是 · true';
    return typeof value==='string'?value:JSON.stringify(value);
  }
  function diff(prev,current,labels={}) {
    const a=flatten(prev?.params),b=flatten(current.params);
    const fields=[...new Set([...Object.keys(b),...Object.keys(a)])];
    const label=k=>k.split('.').map(part=>labels[part]||part).join(' / ');
    const changed=k=>JSON.stringify(a[k])!==JSON.stringify(b[k]);
    const headers=['参数',...(prev?[prev.tag]:[]),current.tag];
    const line=k=>tr(['<span>'+esc(label(k))+'</span><code>'+esc(k)+'</code>',
      ...(prev?[esc(pretty(a[k]))]:[]),esc(pretty(b[k]))],prev&&changed(k)?'selected':'');
    return '<div class="param-table">'+(prev?table(headers,fields.filter(changed).map(line),'这两份参数快照相同'):'')+
      '<details'+(prev?'':' open')+'><summary>全部参数 · '+fields.length+' 项</summary>'+
      table(headers,fields.map(line))+'</details></div>';
  }
  function rowsTable(points,goal,first='分组') {
    return table([first,'信号','有效日','完整','命中',goal,'净收益笔数','净正率','净中位数','下十分位','平均超额','净均值'],
      points.map(p=>tr([esc(p.label)+(p.is_base?' · 基线':''),p.signals,p.valid_days??p.days??'—',p.n,p.wins,
        '<b>'+percent(p.win)+'</b>',p.returns??p.n,percent(p.positive_rate),pc(p.median),pc(p.tail),pc(p.excess),pc(p.mean)],p.is_base?'selected':'')));
  }
  function chart(host,points,goal) {
    const pair=make('div','evidence-plots');
    host.append(pair);
    for(const lines of [[[goal,'win','#2262a8'],...(goal==='净正率'?[]:[['净正率','positive_rate','#a2640f']])],
      [['净中位数','median','#18735e'],['平均超额','excess','#8353b2']]]){
      const graph=make('div','chart evidence-plot');
      pair.append(graph);
      requestAnimationFrame(()=>{
        if(!graph.isConnected)return;
        if(!points.some(p=>lines.some(([,k])=>Number.isFinite(p[k])))){
          graph.classList.add('empty');graph.textContent='当前范围缺少可用的'+lines[0][0]+'数据';return;
        }
        ensureChart(graph,{animation:false,grid:{left:51,top:42,right:18,bottom:54},
          legend:{top:5,icon:'roundRect',itemHeight:4,itemWidth:15,textStyle:{fontSize:12,color:'#354d68'}},
          tooltip:{trigger:'axis',confine:true,formatter(items){
            const d=points[items[0].dataIndex];
            return '<b>'+esc(d.label)+(d.is_base?' · 基线':'')+'</b><br>命中 '+d.wins+' / '+d.n+
              lines.map(([s,k])=>'<br>'+s+'　'+percent(d[k])).join('');
          }},
          xAxis:{type:'category',data:points.map(p=>p.label),axisTick:{show:false},
            axisLabel:{fontSize:11,rotate:points.length>5?24:0,hideOverlap:true,width:72,overflow:'truncate'}},
          yAxis:{type:'value',scale:true,splitNumber:4,axisLabel:{formatter:'{value}%',fontSize:10},
            splitLine:{lineStyle:{color:'#e6ebf1'}}},
          series:lines.map(([name,k,color])=>({type:'line',name,smooth:false,connectNulls:false,symbol:'circle',
            itemStyle:{color},lineStyle:{width:2},data:points.map(p=>({value:p[k]??null,symbolSize:p.is_base?11:6}))}))});
      });
    }
  }
  function plot(host,points,goal,label) {
    host.replaceChildren();
    chart(host,points,goal);
    host.append(make('div','',rowsTable(points,goal,label)));
  }
  // 冻结逐笔的分层诊断。只有训练切点可作为固定强度档，其他特征仅作描述。
  function observed(host,rows,v,horizon,short,labels) {
    const goal=short?'三日触板率':'净正率';
    const data=rows.map(r=>{
      const net=short?r.exit?.net:r[horizon]?.[1];
      return {day:r.day,score:r.score,rank:r.rank,values:r.values,net,excess:short?r.exit?.excess:r[horizon]?.[2],
        win:short?(r.first_hit==null?null:r.first_hit>0):(Number.isFinite(net)?net>0:null)};
    });
    const fields=new Set();
    for(const r of data)for(const [k,x] of Object.entries(r.values||{})){
      if(Number.isFinite(x)&&!/(index|date|time|^id$|行业组)/i.test(k))fields.add(k);
    }
    const cuts=v.cuts?.length?v.cuts:v.bounds?.length&&v.periods.train.signals?v.bounds:v.previewCuts||[];
    const field=select('分层因子',[['','强度分数'],...[...fields].sort().map(k=>[k,labels[k]||k])],'');
    const rank=select('分层排名',[['0','全部名次'],['1','原榜首'],['3','原前三']],'0');
    const title=make('div','chart-title','分数与因子分层 · '+esc(v.tag)+' · '+horizon+' 日');
    const controls=make('div','toolbar'),note=make('p','caption'),body=make('div');
    controls.append(field,rank);
    host.replaceChildren(title,controls,note,body);
    function draw(){
      const key=field.value,read=r=>key?r.values?.[key]:r.score;
      const selected=data.filter(r=>rank.value==='0'||r.rank<=Number(rank.value));
      const values=selected.filter(r=>Number.isFinite(read(r)));
      const sorted=values.map(read).sort((a,b)=>a-b);
      const limits=key&&sorted.length?[...new Set([.2,.4,.6,.8].map(p=>quantile(sorted,p)))]:cuts;
      const points=[];
      if(limits.length)for(let i=0;i<=limits.length;i++){
        const subset=values.filter(r=>(!i||read(r)>limits[i-1])&&(i===limits.length||read(r)<=limits[i]));
        const label=i===0?'≤ '+num(limits[0],3):i===limits.length?'> '+num(limits[i-1],3):
          '('+num(limits[i-1],3)+', '+num(limits[i],3)+']';
        points.push({...metrics(subset),label});
      }
      note.textContent=(key?'按当前已选样本的数值分位分组，缺值 '+(selected.length-values.length)+' 笔。仅描述样本内关联，未重新选股。':
        v.previewCuts?'近期无训练段，借用同版本历史分钟抽样训练段切点，指数使用 ETF 代理，仅作分层观察。':
        v.fixed_cuts?'按预设强度边界分组，同分不拆。':
        limits.length?'按训练期固定切点从低到高分组，同分不拆。':'训练样本不足，仅报告原始名次。')+
        '表中切点显示三位小数，实际使用原值。'+(short?'触板按三日完整窗口，净收益只计已退出。超额对照沪深 300 从买入日开盘到退出日收盘，盘中退出有时点差。':'胜率按扣费后正收益计算。');
      body.replaceChildren();
      if(points.length)chart(body,points,goal);
      const groups=[...points,{label:'当前范围',is_base:true,...metrics(selected)}];
      if(rank.value==='0')for(const n of [1,3])groups.push({label:n===1?'原榜首':'原前三',...metrics(data.filter(r=>r.rank<=n))});
      body.append(make('div','',rowsTable(groups,goal,field.selectedOptions[0].text)));
    }
    controls.onchange=draw;
    draw();
  }
  // 仅将同批次、同算法且恰好有一个数值键不同（含显式关闭）的版本放在一起。
  function contrasts(data) {
    const versions=data.versions.filter(v=>data.archive?.[v.tag]).map(v=>[v,flatten(data.archive[v.tag])]);
    const groups=[];
    for(const [v,base] of versions){
      for(const [key,x] of Object.entries(base)){
        if(!(Number.isFinite(x)||x===null)||!key.startsWith('筛选.'))continue;
        const matches=versions.filter(([,b])=>(Number.isFinite(b[key])||b[key]===null)&&Object.keys(base).length===Object.keys(b).length&&
          Object.keys(base).every(k=>k===key||JSON.stringify(base[k])===JSON.stringify(b[k])));
        if(matches[0][0]!==v||new Set(matches.map(([,b])=>b[key])).size<2)continue;
        groups.push({key,items:matches.sort((a,b)=>(a[1][key]??Infinity)-(b[1][key]??Infinity)).map(([version,b])=>({version,value:b[key]}))});
      }
    }
    return groups;
  }
  function versionCurves(host,data,period,horizon,labels) {
    const groups=contrasts(data);
    host.replaceChildren();
    host.hidden=!groups.length;
    if(!groups.length)return;
    if(data.pulse_short)groups.sort((a,b)=>Number(b.key.startsWith('筛选.rules.'))-Number(a.key.startsWith('筛选.rules.')));
    const picker=select('版本因子',groups.map(({key,items},i)=>[i,(labels[key.split('.').at(-1)]||key)+' · '+items.map(x=>x.version.tag).join(' / ')]),0);
    const bar=make('div','toolbar'),body=make('div'),caption=make('p','caption');
    const short=data.pulse_short;
    const rank=select('版本曲线排名',[['three','原前三'],['all','全部留存']],'three');
    bar.append(picker,rank);
    host.append(make('div','chart-title','单一参数不同的历史版本 · '+horizon+' 日'),bar,caption,body);
    function draw(){
      const group=groups[picker.value];
      const points=group.items.map(({version:v,value})=>{
        const s=v.periods[period],a=short?s[rank.value]:s[rank.value==='all'?'horizons':'top'][horizon];
        return {label:v.tag+' · '+(value??'关闭'),signals:s.signals,days:a.days,n:a.n,
          wins:short?a.hits:a.win==null?0:Math.round(a.n*a.win/100),win:short?a.hit:a.win,
          positive_rate:a.win,median:a.median,returns:short?a.closed:a.n,tail:a.tail,excess:a.excess,mean:a.mean};
      });
      caption.textContent=group.key+' · 仅配对本批次中可核对的参数差异。各点来自独立版本的原始回测，横轴按参数档等距排列。信号数为全部留存，完整笔数按所选名次计算。';
      plot(body,points,short?'三日触板率':'净正率','版本 · 取值');
    }
    bar.onchange=draw;
    draw();
  }
  return {diff,metrics,plot,observed,rowsTable,contrasts,versionCurves};
}
