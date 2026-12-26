/* 每个图按信号日期定位。只读信号时已有的字段，后续路径单独着色。 */
function strategyNeedsBenchmark(key) {
  return ['conditional_strength','market_regime_strategy','astra_index','astra_rotation','astra_repair'].includes(key);
}

function strategyChart(box,row,payload,key,{esc,num,pct,computeMA,ensureChart,unpack}) {
  const k=row.kline, v=row.values||row, code=row.code, version=row.version||'';
  const date=row.day||k.dates.at(-1), i=k.dates.indexOf(date);
  const red='#c63d50',green='#10836b',blue='#2262a8',gold='#b77515',purple='#7553a8',ink='#173452';
  const el=(tag,style,html='')=>{
    const node=document.createElement(tag);
    node.className=style;
    node.innerHTML=html;
    return node;
  };
  if(i<0){box.textContent='日线未覆盖该信号日';return;}
  box.replaceChildren();
  box.className='expand-box strategy-chart';
  box.dataset.strategy=key;
  // 观察长度、均线、信号名。区间形态的起点按事件日期再扩展。
  const tiger=/^([JE])[123]$/.test(version)&&key.startsWith('tiger');
  const shape=key==='shape_review';
  const emei=tiger&&key==='tiger_strategy';
  const rejected=tiger&&row.matched===false;
  const presets={
    volume_rally:[18,[5,20],'放量急拉'],shape_review:[31,[5,20],'确认日 T'],
    historical_spike:[35,[5,20],'30 日异动'],bottom_surge:[60,[10,20],'一分钟异动'],sentiment:[32,[10],'涨停'],trend:[70,[20,60],'主升观察'],
    tiger_capture:[18,[],'B 板确认'], tiger_strategy:[15,[20],'B 板放量'],
    railroad_strategy:[42,[10,20,250],'强势回踩'], bottom_volume_board:[23,[10],'量能维持'],
    weak_to_strong:[12,[],'高开确认'], offensive_intraday:[8,[],'进攻信号'],
    index_rebound:[8,[],'企稳后启动'], conditional_strength:[30,[],'相对强势'],
    market_regime_strategy:[30,[],'强度越线'],
    ref_turtle_trade:[24,[],'突破前高'], ref_ma_volume:[24,[5,20],'均线放量'],
    ref_high_tight_flag:[30,[10],'高位收紧'], ref_limit_up_shakeout:[9,[],'开板换手'],
    ref_uptrend_limit_down:[26,[20,60],'趋势跌停'], ref_rps_breakout:[35,[20],'强势近高'],
    ref_morning_star:[7,[5],'晨星确认'], ref_multi_party_cannon:[9,[20],'第三根阳线'],
    ref_new_stock_drawdown:[40,[],'新股回撤'], ref_2560:[26,[10,25],'均线突破'],
    ref_multi_golden_cross:[25,[5,20],'多重金叉'], ref_resistance_breakout:[32,[],'突破平台'],
    ref_golden_triangle:[25,[5,10,20],'三角确认'], ref_limit_up_pullback:[12,[5],'回踩转强'],
    ref_main_uptrend_dip_buy:[25,[5],'回撤突破'], ref_oversold_rebound:[30,[10],'超跌反弹'],
    ref_low_stabilize:[22,[10],'低位企稳'], ref_immortal_guidance:[15,[],'上影确认'],
    ref_leader:[10,[],'龙头信号'], astra_rotation:[22,[5],'行业轮动'],
    astra_daily:[12,[5],'日线回撤'], astra_theme:[10,[],'题材扩散'],
    astra_index:[22,[20],'宽度信号'], astra_repair:[12,[5],'分歧修复']
  };
  if(tiger)presets[key]=[18,[],rejected?'未通过':emei?'首次触及':'二板确认'];
  const [before,averages,signal]=row.waveCase?[8,[],'复核日 · 未达双波']:presets[key]||[20,[5,20],'信号'];
  const rally=key==='volume_rally',surge=key==='bottom_surge',pulse=key==='offensive_intraday', rebound=key==='index_rebound', minute=pulse||rebound||surge||rally;
  const rallyGain=rally&&v.gain>4.5&&v.gain<4.505?String(v.gain):num(v.gain);
  const relative=strategyNeedsBenchmark(key);
  const days=v.window_dates?.split(',')||[];
  const entries=[],levels=[],info=[];
  let begin=Math.max(0,i-before), area=null;
  function mark(at,name,color=blue,position='above',value=null) {
    if(at<0||at>=k.dates.length)return;
    entries.push({at,name,color,position,value});
  }
  function range(at,label) {
    if(at>=0&&at<i) {
      area=[at,i,label];
      begin=Math.max(0,at-(key.startsWith('tiger')?60:5));
      mark(at,label,gold);
    }
  }
  function level(value,name) {
    if(Number.isFinite(value)&&value>0) levels.push({value,name});
  }
  function fact(name,value,unit='',digits=2) {
    if(value==null||value===''||typeof value==='boolean')return;
    info.push([name,(typeof value==='number'?num(value,digits):String(value))+unit]);
  }
  const priceAt=(date,field)=>k[field][k.dates.indexOf(date)];
  if(shape) {
    const first=k.dates.indexOf(v.first);
    if(first>=0 && first<i) {
      area=[first,i,'首板回封'];
      mark(first,'首板回封',gold,'below',k.close[first]);
    }
    level(k.close[i],'确认收盘');
    fact('首板收盘',k.close[first],' 元');
    fact('确认收盘',k.close[i],' 元');
    fact('确认日最高',k.high[i],' 元');
    fact('确认日最低',k.low[i],' 元');
  } else if(tiger) {
    range(k.dates.indexOf(v.a_date),rejected?'对照首板':'放量首板');
    const floor=emei?v.a_low:v.a_low*.96;
    const ceiling=v.a_high*(emei?1.10:1.04);
    level(floor,emei?'首板最低':'下界 −4%');
    level(ceiling,emei?'突破线 +10%':'上界 +4%');
    fact('首板收盘',v.a_close);fact('首板 / 60 日均量',v.vol_ratio,' 倍',3);
    fact('60 日天量',v.volume_record?'是':'否');fact('中间交易日',v.interval,' 日',0);
    fact(row.basis==='entry'?'开盘价 × 2':'首板收盘 × 2',v.target);fact('整理最低',v.min_low);fact('整理最高',v.max_high);
    if(area)fact('首板前历史',area[0]-begin,' 日',0);
    if(!emei){
      fact('二板 / 首板量',v.b_vol_ratio,' 倍',3);
      fact('整理期最高日内涨幅',v.max_intraday_pct,'%',3);
    }else if(version==='E2'){
      fact('平均振幅',v.amplitude_pct,'%');
      fact('上影达标',v.upper_days,' 日 · '+num(v.upper_pct)+'%',0);
      fact('下影达标',v.lower_days,' 日 · '+num(v.lower_pct)+'%',0);
    }
    if(rejected)box.append(el('p','note',esc(row.detail)));
  } else if(key.startsWith('tiger')) {
    range(k.dates.indexOf(v.a_date||row.a_date),'A 板');
    level(priceAt(v.a_date,'open'),'A 板开盘');
    fact('两板间隔',v.interval??(area?i-area[0]:null),' 日',0);
    fact('B / A 成交量',v.vol_ratio,' 倍');
    fact('盘中破位',v.break_pct,'%');
  } else if(key==='bottom_volume_board') {
    range(k.dates.indexOf(v.board_date),'放量首板');
    level(priceAt(v.board_date,'open'),'首板开盘');
    fact('首板放量',v.vol_ratio,' 倍');fact('维持量比',v.sustain_ratio,' 倍');
    fact('整理',v.days_after,' 日',0);fact('低点抬升',v.lift,'%');
  } else if(key==='weak_to_strong') {
    level(k.close[i-1],'昨收');
    mark(i-1,'昨日收盘',gold,'below',k.close[i-1]);
    for(let j=Math.max(1,i-10);j<i-1;j++) {
      if(k.close[j]>=k.close[j-1]*1.095)mark(j,'近板',purple);
    }
    fact('昨收',v.y_close??k.close[i-1]);fact(row.source==='auction_live'?'竞价':'开盘',k.open[i]);
    fact('高开',v.open_up_pct,'%');fact(v.auction_volume!=null?'竞价量比':'昨日量比',v.vol_ratio,' 倍');
    if(row.source==='auction_live')fact('竞价量',v.auction_volume,' 手',0);
  } else if(key==='railroad_strategy') {
    area=[Math.max(0,i-19),i,'20 日回撤窗口'];
    const high=k.high.slice(area[0],i+1);
    const peak=area[0]+high.indexOf(Math.max(...high));
    const low=k.low.slice(peak,i+1);
    const trough=peak+low.indexOf(Math.min(...low));
    if(peak!==i)mark(peak,'20 日高点',gold);
    mark(trough,'回撤低点',purple,'below');
    fact('RPS120',v.rps120);fact('RPS250',v.rps250);
    fact('MA20 乖离',v.ma20_gap,'%');fact('20 日最大回撤',v.max_drawdown_20d,'%');
  } else if(key==='conditional_strength') {
    if(v.box60!=null){
      begin=Math.max(0,i-59);
      area=[Math.max(0,i-19),i,'近 20 日活跃窗口'];
      if(i>=59){
        level(Math.max(...k.high.slice(begin,i+1)),'60 日高');
        level(Math.min(...k.low.slice(begin,i+1)),'60 日低');
      }
      fact('60 日箱宽',v.box60,'%');fact('120 日箱宽',v.box120,'%');
      fact('20 日振幅中位',v.median_range20,'%');fact('收涨 ≥3%',v.rally_days20,' 天',0);
      fact('20 日波动率',v.sigma20,'%');
    }
    fact('统计窗口',v.window,' 日',0);
    for(const [f,t] of [['resist','抗跌'],['attack','横盘进攻'],['follow','上涨跟随']])
      fact(t,v[f],v[f+'_n']!=null?'% / '+v[f+'_n']+' 日':'');
  } else if(key==='market_regime_strategy') {
    fact('下跌 / 震荡 / 上涨',[v.n_down,v.n_sideways,v.n_up].join(' / '),' 个窗口');
    fact('平均超额',v.avg_excess_pct,'%');fact('强度',v.score_pct);
  } else if(rally) {
    fact('强度',row.score,' 分');fact(v.duration+' 分钟急拉',rallyGain,'%');fact('放量',v.ratio,' 倍');
    fact('黄线上移',v.yellow_gain,'%',3);fact('黄线最大回撤',v.yellow_draw,'%',3);
    fact('最小均价溢价',v.floor,'%',3);
  } else if(surge) {
    fact('前 30 日天量比',v.peak_multiple,' 倍');fact('一分钟涨幅',v.minute_gain,'%');
    fact('拉升角度',v.angle,'°');fact('昨收离低点',v.low_distance,'%');
  } else if(pulse) {
    fact('近 5 日收盘板',v.board_5,' 次',0);fact('近 10 日收盘板',v.board_10,' 次',0);
    if(v.last_board)fact('上次涨停',v.last_board);

    if(days.length>1)range(k.dates.indexOf(days[0]),'观察开始');
    if(v.last_force!=null)fact('昨日 → 今日强度',[v.prev_force,v.last_force].map(x=>num(x,1)||'—').join(' → '));
    fact(v.wave_days?'窗口有效波':'原版脉冲',v.cnt,' 次',0);fact('流通市值',v.float_cap,' 亿');fact('换手',v.turnover,'%');
  } else if(rebound) {
    fact('指数下跌',v.index_drop,'%');fact('同期个股',v.stock_hold,'%');
    fact('随后拉升',v.attack_gain,'%');fact('斜率',v.attack_slope,'% / 分',3);
  } else if(key.startsWith('astra_')) {
    const factors={astra_rotation:['行业相对强度','五日涨幅','二十日涨幅'],astra_daily:['三日涨幅','量比','日内涨幅'],
      astra_index:['主板宽度','RSRS','波动率'],astra_theme:['同业近板家数','近板占比','五日涨幅'],
      astra_repair:['行业相对强度','日内涨幅','主板宽度']};
    for(const f of factors[key]) {
      if(f==='近板占比'&&v[f]!=null)fact(f,100*v[f],'%');
      else fact(f,v[f],['RSRS','量比','同业近板家数'].includes(f)?'':'%');
    }
    if(key==='astra_daily')range(i-3,'三日前');
  } else {
    if(v.lu_date)range(k.dates.indexOf(v.lu_date),'前次涨停');
    if(['ref_morning_star','ref_multi_party_cannon'].includes(key))range(i-2,'首日');
    if(key==='ref_high_tight_flag')area=[Math.max(0,i-9),i,'近 10 日整理'];
    if(key==='ref_immortal_guidance'&&v.days>0)range(i-v.days,'上影线');
    for(const [f,t] of Object.entries({high_20:'前 20 日高',roll_high:'区间高点',platform_high:'压力',platform_low:'支撑',
      r_price:'突破位',half_price:'半分位',y_close:'昨收',high_max:'上市高点'}))level(v[f],t);
    for(const [f,t] of Object.entries({vol_ratio:'量比',rps120:'RPS120',rise_pct:'涨幅',third_rise:'第三日涨幅',
      drawdown_pct:'回撤 %',pullback_days:'回踩日数',pullback_pct:'回调 %',decline_pct:'下跌 %',range_pct:'平台振幅 %',
      K:'K',D:'D',upper_shadow:'上影线',vol_growth_pct:'增量 %',amount_yi:'成交额（亿）',momentum:'动量',amp10:'10 日振幅'}))fact(t,v[f]);
    if(Array.isArray(v.features))fact('特征',v.features.join(' · '));
  }
  if(rally)mark(i,'急拉 '+v.attack.slice(0,2)+':'+v.attack.slice(2),gold,'above',v.attack_price*k.close[i]/v.day_close);
  else mark(i,signal,rejected?purple:blue,'above',key==='weak_to_strong'?k.open[i]:emei&&!rejected?v.trigger_price:null);
  const entry=k.dates.indexOf(row.start||row.buy_date);
  if(entry>i)mark(entry,'次日开盘',green,'below',k.open[entry]);
  const endDay=tiger?row.last:row.short?row.exit?.date:row[row.horizon]?.[0]||row.exit_date||row.sell_date;
  const exit=k.dates.indexOf(endDay);
  if(tiger&&row.hit_day&&v.target!=null)mark(k.dates.indexOf(row.hit_day),'首次倍价',red,'above',v.target);
  if(tiger&&row.peak_day&&row.peak_day!==row.hit_day)mark(k.dates.indexOf(row.peak_day),'区间最高',gold);
  const exitLabel=shape?'T+'+(exit-i):row.short?row.exit?.reason:'观察截止';
  if(exit>i)mark(exit,exitLabel,purple,tiger?'below':'above',row.short?row.exit.price:k.close[exit]);
  const known=info.length;
  if(tiger){
    if(row.start)fact('次日开盘',row.price);fact('期末净收益',row.net,'%');fact('超额',row.excess,'%');fact('区间最高',row.peak);fact('观察截止',row.end);
    fact(row.phase==='sellable'?'可卖期倍数':'区间倍数',row.multiple,' ×',3);fact('60 日结果',row.status);
  }
  if(row.short&&row.first_hit>0)fact('首次触板','D+'+row.first_hit);
  if(row.short&&row.exit)fact('退出净收益',row.exit.net,'%');
  if(row.horizon)fact(row.horizon+' 日净收益',row[row.horizon]?.[1],'%');
  const head=el('div','pattern-head','<strong>'+esc(row.name)+' <small>'+esc(code)+'</small></strong><span>'+
    esc(date)+' · '+esc(version)+' · '+signal+'</span>');
  box.append(head,el('div','pattern-facts',info.map(([f,t])=>'<span>'+esc(f)+' <b>'+esc(t)+'</b></span>').join('')));
  if(minute) {
    const holder=el('div','minute-focus','加载信号分钟线…');
    box.append(holder);
    loadMinutes(holder).catch(()=>{holder.textContent='该次信号缺分钟切片，仅展示已有日线。';});
  }
  const bar=el('div','toolbar pattern-bar'), alerts=el('div','event-strip'), legend=el('div','line-legend');
  const graph=el('div','chart pattern-price'), caption=el('div','caption pattern-note');
  const nearEnd=Math.min(k.dates.length,Math.max(i+(tiger?(row.last?0:60):row.short||pulse?3:Number(row.horizon)||5),exit)+1);
  box.append(bar,alerts,legend,graph,caption);
  const windows=[['信号窗口',begin,nearEnd],['截至信号日',begin,i+1],['完整走势',0,k.dates.length]];
  for(const [label,a,b] of windows) {
    const button=el('button','btn',label);
    button.onclick=()=>draw(a,b,button);
    bar.append(button);
  }
  if(typeof v.detail==='string')box.append(el('p','caption',esc(v.detail)));
  requestAnimationFrame(()=>{if(box.isConnected)(shape?bar.children[2]:bar.firstChild).click();});

  function draw(start,end,button) {
    for(const b of bar.children)b.classList.toggle('active',b===button);
    const dates=k.dates.slice(start,end), length=dates.length;
    const facts=box.querySelector('.pattern-facts');
    Array.from(facts.children).forEach((node,index)=>{node.hidden=index>=known&&end<=i+1;});
    const visibleLevels=levels.slice();
    if(tiger&&v.target!=null&&v.target<=Math.max(...k.high.slice(start,end))*1.04)visibleLevels.push({name:row.basis==='entry'?'买价两倍':'首板两倍',value:v.target});
    const visible=entries.filter(p=>p.at>=start&&p.at<end).sort((a,b)=>a.at-b.at);
    const lines=[];
    const line=(name,values,color,type='solid')=>{
      if(values.some(Number.isFinite)) lines.push({type:'line',name,data:values,showSymbol:false,
        lineStyle:{color,width:1.55,type},itemStyle:{color},z:4});
    };
    averages.forEach((n,j)=>line('MA'+n,(k.ma?.[n]||computeMA(k.close,n)).slice(start,end),[gold,blue,purple][j]));
    if(relative&&payload.benchmark?.dates) {
      const ben=payload.benchmark, index=new Map(ben.dates.map((d,j)=>[d,ben.close[j]]));
      const first=dates.findIndex(d=>index.get(d)>0);
      if(first>=0)line('沪深 300 · 同起点',dates.map(d=>index.has(d)?index.get(d)/index.get(dates[first])*k.close[start+first]:null),gold,'dashed');
    }
    legend.innerHTML=(relative&&!payload.benchmark?'指数对照暂缺':'')+lines.map(x=>'<span style="--c:'+x.lineStyle.color+'">'+x.name+'</span>').join('')+
      visibleLevels.map(x=>'<span style="--c:'+gold+'">'+x.name+' '+num(x.value)+'</span>').join('')+
      (area?'<span style="--c:#b5d0ee">'+esc(area[2])+' → '+(rejected?'对照日':'信号')+'</span>':'');
    alerts.replaceChildren();
    visible.forEach(point=>{
      const btn=el('button','event-tag',k.dates[point.at].slice(5)+' '+esc(point.name));
      btn.style.setProperty('--c',point.color);
      btn.onclick=()=>window.echarts.getInstanceByDom(graph)?.dispatchAction({type:'showTip',seriesIndex:0,dataIndex:point.at-start});
      alerts.append(btn);
    });
    const candle=dates.map((d,j)=>[k.open,k.close,k.low,k.high].map(a=>a[start+j]));
    const volume=dates.map((d,j)=>({value:k.volume[start+j],itemStyle:{color:candle[j][1]>=candle[j][0]?red:green,opacity:.62}}));
    const shade=[];
    const vertical={xAxis:date,lineStyle:{color:blue,width:1.4,type:'dashed'}};
    const volumeLines=[vertical];
    if(tiger&&area){
      const a=area[0];
      if(a>0)shade.push([{xAxis:k.dates[Math.max(a-60,start)],itemStyle:{color:'rgba(183,117,21,.045)'}},{xAxis:k.dates[a-1]}]);
      if(i-a>1)shade.push([{xAxis:k.dates[a+1],yAxis:levels[0].value,itemStyle:{color:'rgba(36,103,168,.10)'}},
        {xAxis:k.dates[i-1],yAxis:levels[1].value}]);
      if(a>=60)volumeLines.push({yAxis:Math.max(...k.volume.slice(a-60,a)),lineStyle:{color:purple,type:'dashed'}});
      if(version==='J2')volumeLines.push({yAxis:k.volume[a]*1.5,lineStyle:{color:blue,type:'dashed'}});
      volume[a-start].itemStyle={color:gold,opacity:1};
      if(v.vol_ratio>0)volumeLines.push({yAxis:1.5*k.volume[a]/v.vol_ratio,lineStyle:{color:gold,type:'dotted'}});
    } else if(area)shade.push([{xAxis:k.dates[area[0]],itemStyle:{color:'rgba(62,125,177,.075)'}},{xAxis:date}]);
    if(end>i+1)shade.push([{xAxis:date,itemStyle:{color:'rgba(16,131,107,.055)'}},{xAxis:dates.at(-1)}]);
    const axis={type:'category',data:dates,axisLine:{show:false},axisTick:{show:false},axisPointer:{label:{show:false}}};
    const marker=visible.map((p,j)=>{
      const top=p.position==='above', at=k.dates[p.at];
      const name=p.name;
      const edge=p.at-start<length*.19?'left':p.at-start>length*.78?'right':'center';
      const label=p.name===signal||(p.at===area?.[0]||p.name==='20 日高点')&&i-p.at>length*.19;
      return {name,coord:[at,p.value??(top?k.high:k.low)[p.at]],symbol:p.value==null?'triangle':'circle',
        symbolRotate:top?180:0,symbolSize:p.at===i?12:9,symbolOffset:[0,p.value==null?(top?-7:7):0],
        itemStyle:{color:p.color,borderColor:'#fff',borderWidth:1.2},
        label:{show:label,formatter:name,position:top?'top':'bottom',align:edge,color:'#fff',fontSize:11,
          backgroundColor:p.color,padding:[4,6],borderRadius:4}};
    });
    const formatVolume=x=>x==null?'—':Math.abs(x)>=1e8?num(x/1e8,1)+'亿':Math.abs(x)>=1e4?num(x/1e4,1)+'万':num(x,0);
    const extent=({min,max})=>Math.max((max-min)*.22,max*.008);
    ensureChart(graph,{
      animation:false,axisPointer:{link:[{xAxisIndex:[0,1]}]},
      grid:[{left:55,right:16,top:16,bottom:119},{left:55,right:16,height:58,bottom:49}],
      tooltip:{trigger:'axis',confine:true,backgroundColor:ink,borderWidth:0,textStyle:{color:'#fff',fontSize:12},
        formatter(params){
          const j=params[0].dataIndex,t=start+j;
          const change=k.close[t-1]?pct(100*(k.close[t]/k.close[t-1]-1)):'';
          const formation=tiger&&area&&t>area[0]&&t<i&&k.close[t-1];
          const ratio=x=>num(100*x/k.close[t-1],3)+'%';
          const extra=!formation?'':emei?'<br>振幅 '+ratio(k.high[t]-k.low[t])+'　上影 '+ratio(k.high[t]-Math.max(k.open[t],k.close[t]))+
            '　下影 '+ratio(Math.min(k.open[t],k.close[t])-k.low[t]):'<br>盘中最高相对昨收 '+ratio(k.high[t]-k.close[t-1]);
          return '<b>'+dates[j]+'　'+change+'</b><br>开 '+num(k.open[t])+'　收 '+num(k.close[t])+
            '<br>高 '+num(k.high[t])+'　低 '+num(k.low[t])+'<br>成交量 '+formatVolume(k.volume[t])+extra+
            (shape&&t>i?'<br>T+'+(t-i)+' 相对确认收盘 '+pct(100*(k.close[t]/k.close[i]-1)):'')+
            lines.map(x=>'<br>'+x.name+'　'+(num(x.data[j])||'—')).join('')+
            visible.filter(p=>p.at===t).map(p=>'<br>◆ '+esc(p.name)).join('');
        }},
      xAxis:[{...axis,axisLabel:{show:false}},{...axis,gridIndex:1,axisLabel:{color:'#687d90',hideOverlap:true,formatter:d=>d.slice(5)}}],
      yAxis:[{scale:true,splitNumber:4,min:o=>o.min-extent(o),max:o=>o.max+extent(o),
        axisLabel:{color:'#687d90',formatter:x=>num(x)},splitLine:{lineStyle:{color:'#e7edf2'}}},
        {gridIndex:1,min:0,splitNumber:1,axisLabel:{formatter:formatVolume,color:'#687d90',fontSize:10},splitLine:{show:false}}],
      dataZoom:[{type:'inside',xAxisIndex:[0,1],zoomOnMouseWheel:'ctrl',moveOnMouseWheel:false},
        {type:'slider',xAxisIndex:[0,1],height:14,bottom:4,brushSelect:false,showDetail:false,borderColor:'transparent',fillerColor:'#c4dcf088'}],
      series:[{name:'日线',type:'candlestick',data:candle,barMaxWidth:24,
        itemStyle:{color:red,color0:green,borderColor:red,borderColor0:green},
        markArea:{silent:true,data:shade},markPoint:{data:marker,silent:true},
        markLine:{symbol:'none',silent:true,label:{show:false},data:[vertical,...visibleLevels.map(l=>({yAxis:l.value,lineStyle:{color:gold,type:'dashed'}}))]}},
        ...lines,{name:'成交量',type:'bar',xAxisIndex:1,yAxisIndex:1,data:volume,barMaxWidth:24,
          markLine:{symbol:'none',silent:true,label:{show:false},data:volumeLines}}]
    });
    if(shape) {
      box.dataset.signalOnly=String(end===i+1);
      caption.textContent=dates[0]+' 至 '+dates.at(-1)+' · 未复权 · 元 / 股 · 首板前 '+(i-start-1)+' 日，'+
        (end>i+1?'浅绿区为确认后 '+(end-i-1)+' 个交易日。':'截至确认日收盘。');
      return;
    }
    caption.textContent=(tiger?'浅金区为首板前历史，蓝区为整理边界。金色量柱为首板，金色点线为前 60 日均量的 1.5 倍。'+(area?.[0]>=60?'紫线为前 60 日最大量。':'前置行情不足 60 日。')+(version==='J2'?'蓝线为二板最低量。':'')+'':'')+dates[0]+' 至 '+dates.at(-1)+' · '+length+' 根日线 · '+(end>i+1?'浅绿区为信号后走势。':'')+
      (row.source==='auction_live'&&k.volume[i]==null?'末根仅含竞价报价，尚无全天成交量。':'')+
      (row.session!=null||row.signal_open!=null?'信号当日开盘为起点，当日不可卖出。':row.start?'次日开盘为回测起点。':'信号当日不可买入。');
  }

  async function loadMinutes(host) {
    const data=await unpack('data/minute_paths/'+(row.minuteSet||'recent')+'/'+code.slice(-2)+'.bin');
    if(!days.length)throw Error('missing interval');
    const clock=t=>String(t).slice(0,2)+':'+String(t).slice(2);
    const bar=el('div','toolbar'), chart=el('div','chart minute-chart'), details=el('div','event-strip');
    host.replaceChildren(bar,chart,details);
    const profile=/^(v5|S\d|T\d)/.test(version)?'strict':['v4a','v4b'].includes(version)?version:'v3';
    const indexName=row.minuteSet==='sample'?'510300 代理':'沪深 300';
    const paths=days.map(d=>data[code+'@'+d+(rally?'@rally':rebound?'@'+v.trough+'@'+v.attack:'')]);
    if(!paths.some(Boolean))throw Error('missing data');
    const marks=j=>paths[j]?.marks?.[profile]||[];
    const waves=j=>v.wave_days?.[days[j]]??paths[j]?.waves;
    const modern=!!v.wave_days||row.waveCase;
    let review=modern||(!row.short&&!row.horizon);
    const footer=el('div','caption');
    host.append(footer);
    function drawRally(source,all,align){
      const price=align(source.close),yellow=align(source.yellow),vol=align(source.volume.map(x=>x/100));
      const start=all.indexOf(v.attack),end=all.indexOf(v.finish);
      const axis={type:'category',data:all,axisTick:{show:false},axisLine:{lineStyle:{color:'#c4d2df'}}};
      const shade={silent:true,data:[[{xAxis:v.base_time,itemStyle:{color:'#edaa3433'}},{xAxis:v.finish}]]};
      chart.classList.add('wave-chart');
      const graph=ensureChart(chart,{
        animation:false,axisPointer:{link:[{xAxisIndex:[0,1]}]},
        grid:[{left:54,right:20,top:35,bottom:127},{left:54,right:20,bottom:44,height:65}],
        tooltip:{trigger:'axis',confine:true,formatter:items=>{
          const ix=items[0]?.dataIndex;
          if(ix==null||price[ix]==null)return '此分钟无独立报价';
          return '<b>'+clock(all[ix])+'</b><br>分时 '+num(price[ix])+' 元<br>黄线 '+num(yellow[ix],3)+
            ' 元<br>成交 '+num(vol[ix],0)+' 手'+(yellow[ix]>0?'<br>距黄线 '+pct((price[ix]/yellow[ix]-1)*100):'');
        }},
        xAxis:[{...axis,axisLabel:{show:false}},{...axis,gridIndex:1,axisLabel:{formatter:clock,hideOverlap:true}}],
        yAxis:[{scale:true,splitNumber:4,splitLine:{lineStyle:{color:'#e1eaf2'}}},
          {gridIndex:1,min:0,splitNumber:2,axisLabel:{fontSize:10,formatter:x=>x>=10000?num(x/10000,1)+'万':x},splitLine:{show:false}}],
        dataZoom:[{type:'inside',xAxisIndex:[0,1],zoomOnMouseWheel:'ctrl',moveOnMouseWheel:false},
          {type:'slider',xAxisIndex:[0,1],bottom:3,height:14,brushSelect:false,showDetail:false}],
        series:[{name:'分时价',type:'line',data:price,symbol:'none',lineStyle:{color:blue,width:2},markArea:shade,
          markPoint:{silent:true,symbol:'circle',symbolSize:10,itemStyle:{color:'#df8719',borderColor:'#fff',borderWidth:1.5},
            data:[start,end].map((ix,k)=>({coord:[all[ix],price[ix]],label:{show:true,position:k?'top':'bottom',
              formatter:k?clock(v.finish)+' +'+rallyGain+'%':clock(v.attack)+' 起涨',color:'#874c0e',fontSize:11,
              backgroundColor:'#fff4d9',padding:[3,4],borderRadius:4}}))}},
          {name:'成交均价',type:'line',data:yellow,symbol:'none',lineStyle:{color:'#dfa20c',width:2}},
          {name:'成交量（手）',type:'bar',xAxisIndex:1,yAxisIndex:1,barMaxWidth:16,markArea:shade,
            data:vol.map((value,j)=>({value,itemStyle:{color:price[j-1]==null||price[j]===price[j-1]?'#99adc0':price[j]>price[j-1]?red:green}}))}]
      });
      const focus=el('button','btn','放大急拉段'),full=el('button','btn','全日');
      focus.onclick=()=>graph.dispatchAction({type:'dataZoom',startValue:Math.max(0,start-15),endValue:Math.min(all.length-1,end+15)});
      full.onclick=()=>graph.dispatchAction({type:'dataZoom',start:0,end:100});
      bar.append(el('b','',clock(v.base_time)+' '+num(v.base_price)+' → '+clock(v.finish)+' '+num(v.finish_price)),focus,full);
      details.textContent='蓝线为分时价，黄线为累计成交均价，量柱单位为手。橙色区间为当日最强急拉段。';
      footer.textContent='从 '+clock(v.attack)+' 的分钟收盘起核验站上黄线，含 15:00 收盘价。量比基准为此前 '+v.base_n+
        ' 根分钟均量。空白表示没有独立分钟报价。'+(v.minute_source==='extra'?'使用补充分钟快照。':'');
    }
    function drawWave(j,all,align){
      const src=paths[j],list=waves(j), accepted=list.filter(w=>!w.rejected.length);
      const quote=align(src.close),volume=align(src.volume.map(x=>x/100)),path=align(src.pct);
      const avg=align(src.volume.map((_,i,x)=>{
        const prev=x.slice(Math.max(0,i-20),i);
        return prev.length<5?null:prev.reduce((a,b)=>a+b,0)/prev.length/100;
      }));
      const asShare=f=>num(100*f,1)+'%';
      const hands=n=>Math.round(n).toLocaleString('zh-CN')+' 手';
      const axis={type:'category',data:all,axisTick:{show:false},axisLine:{lineStyle:{color:'#c4d2df'}}};
      const shade=accepted.map(w=>[{xAxis:w.start,itemStyle:{color:'#e7a44230'}},{xAxis:w.end}]);
      chart.classList.add('wave-chart');
      const graph=ensureChart(chart,{
        animation:false,axisPointer:{link:[{xAxisIndex:[0,1]}]},
        grid:[{left:53,right:15,top:28,bottom:127},{left:53,right:15,bottom:44,height:65}],
        tooltip:{trigger:'axis',confine:true,backgroundColor:ink,borderWidth:0,textStyle:{color:'#fff',fontSize:12},
          formatter:items=>{
            const i=items[0]?.dataIndex;
            if(i==null||quote[i]==null)return '此分钟无报价';
            const result=list.find(w=>w.end===all[i]);
            return '<b>'+clock(all[i])+'　'+num(quote[i])+' 元　'+pct(path[i])+'</b><br>成交 '+hands(volume[i])+
              (avg[i]>0?'<br>此前均量 '+hands(avg[i])+' · '+num(volume[i]/avg[i])+' 倍':'')+
              (result?'<br>'+(result.rejected.length?'已过滤':'有效攻击波')+' · 三分钟 '+pct(result.gain):'');
          }},
        xAxis:[{...axis,axisLabel:{show:false}},{...axis,gridIndex:1,axisLabel:{formatter:clock,color:'#567187',hideOverlap:true}}],
        yAxis:[{scale:true,splitNumber:4,axisLabel:{formatter:'{value}%',color:'#567187'},splitLine:{lineStyle:{color:'#e1eaf2'}}},
          {gridIndex:1,min:0,splitNumber:2,axisLabel:{color:'#567187',fontSize:10,formatter:x=>x>=10000?num(x/10000,1)+'万':x},splitLine:{show:false}}],
        dataZoom:[{type:'inside',xAxisIndex:[0,1],zoomOnMouseWheel:'ctrl',moveOnMouseWheel:false},
          {type:'slider',xAxisIndex:[0,1],bottom:3,height:14,brushSelect:false,showDetail:false}],
        series:[{name:'分时',type:'line',data:path,symbol:'none',lineStyle:{color:blue,width:2},
          markArea:{silent:true,data:shade},
          markPoint:{silent:true,symbol:'circle',symbolSize:10,itemStyle:{color:'#df8719',borderColor:'#fff',borderWidth:1.5},
            data:accepted.map((w,i)=>({coord:[w.end,path[all.indexOf(w.end)]],name:clock(w.end),
              label:{show:true,formatter:clock(w.end),position:i%2?'bottom':'top',fontSize:11,color:'#8e500e',
                backgroundColor:'#fff4d9',padding:[3,4],borderRadius:4}}))}},
          {name:'分钟成交量（手）',type:'bar',xAxisIndex:1,yAxisIndex:1,barMaxWidth:16,
            data:volume.map((value,i)=>({value,itemStyle:{color:quote[i-1]==null||quote[i]===quote[i-1]?'#99adc0':quote[i]>quote[i-1]?red:green}}))},
          {name:'前 20 分钟均量',type:'line',xAxisIndex:1,yAxisIndex:1,data:avg,symbol:'none',lineStyle:{color:purple,width:1.6}}]
      });
      const full=el('button','btn','全日');
      full.onclick=()=>{
        graph.dispatchAction({type:'dataZoom',start:0,end:100});
        for(const c of details.children)c.setAttribute('aria-pressed','false');
      };
      bar.append(full);
      details.className='wave-list';
      const passed=accepted.length;
      if(!list.length)details.textContent='未出现符合候选条件的完整三分钟拉升。';
      for(const w of [...accepted,...list.filter(w=>w.rejected.length)]){
        const skip=w.rejected.length>0;
        const card=el('button','wave-card'+(skip?' skipped':''),
          '<strong>'+clock(w.start)+'–'+clock(w.end)+'　'+pct(w.gain)+'</strong><b>'+
          (skip?'已过滤':'有效 · '+num(w.score,1)+' 分')+'</b>'+
          '<span>成交 '+hands(w.amount/100)+' · 整段量比 '+num(w.ratio)+' 倍 · 上涨分钟占量 '+asShare(w.up)+'</span>'+
          '<span>起点 '+num(w.base)+' → 峰值 '+num(w.peak)+' → 段末 '+num(w.close)+' · 确认最低 '+num(w.after_low)+'</span>'+
          '<span>波内回撤 '+asShare(w.inner)+' · 段末回吐 '+asShare(w.giveback)+' · 5 分钟回吐 '+asShare(w.after)+'</span>'+
          '<span>基准 '+w.pre_n+' 分钟均量 '+hands(w.pre/100)+' · '+clock(w.check)+' 确认</span>'+
          (skip?'<em>'+esc(w.rejected.join(' · '))+'</em>':''));
        card.setAttribute('aria-pressed','false');
        card.onclick=()=>{
          for(const c of details.children)c.setAttribute('aria-pressed',String(c===card));
          graph.dispatchAction({type:'dataZoom',startValue:Math.max(0,all.indexOf(w.start)-8),endValue:Math.min(all.length-1,all.indexOf(w.check)+7)});
          graph.dispatchAction({type:'showTip',seriesIndex:0,dataIndex:all.indexOf(w.end)});
        };
        details.append(card);
      }
      footer.textContent=(modern?'':'按 W1 复核，原排名不变。')+'有效 '+passed+' 波，过滤 '+(list.length-passed)+' 波。点击各段可放大。橙点仅标有效波末，价格相对首分钟归零。量柱按分钟收盘变化着色，单位为手。紫线是每分钟前最多 20 根均量，整段量比固定使用拉升前基准。回撤与回吐均按峰值减起点的价差计算。';
    }
    if(surge){
      bar.append(el('b','',esc(v.attack+' → '+v.finish+' · '+num(v.angle)+'°')));
      footer.textContent='橙点标记最快的相邻一分钟，两点价差相对前一分钟收盘计算。';
    }else if(rebound){
      bar.append(el('b','',esc(indexName)+' 跌段 → 企稳 → 个股拉升'));
      footer.textContent='以跌段起点同归零。灰区为指数下跌，蓝线为确认时刻，橙区为个股拉升。';
    }
    const last=paths.findLastIndex((path,j)=>path&&(pulse&&review?waves(j)?.some(w=>!w.rejected.length):marks(j).length));
    requestAnimationFrame(()=>{if(host.isConnected)show(last>=0?last:paths.findLastIndex(Boolean));});
    function show(j) {
      const source=paths[j], events=marks(j);
      // 缺报价不挤压时间轴，午休断开交易时钟。
      const all=[];
      for(let m=570;m<=900;m++){
        if(m>690&&m<=780)continue;
        const t=String(Math.floor(m/60)).padStart(2,'0')+String(m%60).padStart(2,'0');
        if(t>=source.times[0]&&t<=source.times.at(-1))all.push(t);
      }
      const positions=new Map(source.times.map((t,i)=>[t,i]));
      const align=values=>all.map(t=>values[positions.get(t)]??null);
      if(rally)return drawRally(source,all,align);
      const path=pulse||surge?{times:all,pct:align(source.pct)}:source;
      if(pulse){
        bar.replaceChildren();
        details.replaceChildren();
        days.forEach((day,i)=>{
          const count=review&&waves(i)?waves(i).filter(w=>!w.rejected.length).length+' 波':marks(i).length+' 次';
          const b=el('button','btn'+(i===j?' active':''),day.slice(5)+' · '+(paths[i]?count:'缺失'));
          b.disabled=!paths[i];
          b.onclick=()=>show(i);
          bar.append(b);
        });
        if(!modern&&source.volume&&waves(j)){
          const toggle=el('button','btn wave-toggle',review?'查看原版标记':'按 W1 复核');
          toggle.onclick=()=>{review=!review;show(j);};
          bar.append(toggle);
        }
        if(review&&source.volume&&waves(j))return drawWave(j,all,align);
        if(modern){
          footer.textContent='该日缺少可复核的分钟量价，未绘制攻击波。';
          window.echarts.getInstanceByDom(chart)?.clear();
          return;
        }
        chart.classList.remove('wave-chart');
        details.className='event-strip';
        footer.textContent='原版标记。以首条分钟价归零，橙点为当时识别的脉冲。点时间可查 3 分钟涨幅和当分钟量比。';
      }
      const trigger=(t,label,color)=>{
        const b=el('button','event-tag',clock(t)+' '+esc(label));
        b.style.setProperty('--c',color);
        b.onclick=()=>window.echarts.getInstanceByDom(chart)?.dispatchAction({type:'showTip',seriesIndex:0,dataIndex:path.times.indexOf(t)});
        details.append(b);
      };
      details.replaceChildren();
      if(pulse) {
        events.forEach(([t,gain,ratio])=>trigger(t,pct(gain)+' · '+num(ratio)+' 倍',gold));
        if(!events.length)details.textContent='当日无独立脉冲';
      } else if(surge){
        trigger(v.attack,'起点',blue);trigger(v.finish,pct(v.minute_gain),gold);
      } else {
        trigger(v.fall_start,'跌段起点',ink);trigger(v.trough,'低点',ink);trigger(v.confirm,'确认',blue);
        trigger(v.attack,'启动',gold);trigger(v.finish,'结束',gold);
      }
      const points=pulse?events.map(e=>e[0]):[v.attack,v.finish];
      const series=[{name:'个股',type:'line',data:path.pct,symbol:'none',lineStyle:{color:blue,width:2.2},itemStyle:{color:blue},
        markPoint:{symbol:'circle',symbolSize:10,label:{show:false},itemStyle:{color:'#e19a27',borderColor:'#fff',borderWidth:1.6},
          data:points.map(t=>({coord:[t,path.pct[path.times.indexOf(t)]]}))},
        markLine:{silent:true,label:{show:false},symbol:'none',data:[{yAxis:0,lineStyle:{color:'#98adbd'}},
          ...(rebound?[{xAxis:v.confirm,lineStyle:{color:blue}}]:[])]}}];
      if(surge)series[0].markArea={silent:true,data:[[{xAxis:v.attack,itemStyle:{color:'#edaa3438'}},{xAxis:v.finish}]]};
      if(rebound) {
        series[0].markArea={silent:true,data:[
          [{xAxis:v.fall_start,itemStyle:{color:'#71819625'}},{xAxis:v.trough}],
          [{xAxis:v.attack,itemStyle:{color:'#edaa3426'}},{xAxis:v.finish}]]};
        series.push({name:indexName,type:'line',data:path.index,symbol:'none',lineStyle:{color:'#718196',width:1.8},itemStyle:{color:'#718196'}});
      }
      ensureChart(chart,{animation:false,grid:{left:54,right:16,top:30,bottom:27},
        tooltip:{trigger:'axis',confine:true,formatter:items=>clock(items[0].axisValue)+items.map(x=>'<br>'+x.marker+x.seriesName+' '+pct(x.value)).join('')},
        legend:{show:rebound,top:0},xAxis:{type:'category',boundaryGap:false,data:path.times,axisLabel:{formatter:clock,hideOverlap:true}},
        yAxis:{scale:true,splitNumber:4,axisLabel:{formatter:'{value}%'},splitLine:{lineStyle:{color:'#e7edf2'}}},series});
    }
  }
}
