// node --test test/test_pattern_charts.js
// 直接运行图表配置生成器，覆盖默认窗口、成交量标记与隐藏后续行情。
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

class Element {
  children = [];
  dataset = {};
  style = {setProperty(){}};
  classList = {toggle(){}};
  isConnected = true;
  append(...nodes) {this.children.push(...nodes);}
  replaceChildren(...nodes) {this.children = nodes;}
  get firstChild() {return this.children[0];}
  click() {this.onclick();}
  querySelector(q) {return this.children.find(n=>n.className.split(' ').includes(q.slice(1)));}
}
const context = {document:{createElement:()=>new Element()},requestAnimationFrame:fn=>fn()};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../front/templates/patterns.js'),'utf8'),context);
const dates=Array.from({length:32},(_,i)=>new Date(Date.UTC(2026,9,i+1)).toISOString().slice(0,10));
const kline={dates,...Object.fromEntries(['open','high','low','close','volume'].map(k=>[k,dates.map(()=>k==='volume'?200:10)]))};

test('历史走势默认包含后续，按确认日切换窗口并隐藏未来标记',()=>{
  const host=new Element();
  let opt;
  const row={day:dates[11],start:dates[12],exit_date:dates[16],kline,values:{first:dates[10]}};
  context.strategyChart(host,row,{},'shape_review',{esc:String,num:String,pct:String,computeMA:x=>x,ensureChart:(_,o)=>{opt=o;}});
  const markers=()=>Array.from(opt.series[0].markPoint.data,p=>p.name);
  assert.deepEqual(markers(),['首板回封','确认日 T','次日开盘','T+5']);
  assert.equal(opt.xAxis[0].data.at(-1),dates[31]);
  assert.deepEqual(Array.from(opt.series,s=>s.name),['日线','MA5','MA20','成交量']);
  host.querySelector('.pattern-bar').children[0].click();
  assert.equal(opt.xAxis[0].data.at(-1),dates[16]);
  host.querySelector('.pattern-bar').children[1].click();
  assert.equal(opt.xAxis[0].data.at(-1),dates[11]);
  assert.deepEqual(markers(),['首板回封','确认日 T']);
  assert.equal(host.dataset.signalOnly,'true');
});

for(const [key,version] of [['tiger_capture','J1'],['tiger_strategy','E1'],['tiger_strategy','v2'],['railroad_strategy','v3a']]) {
  test(key+' '+version,()=>{
    const host=new Element();
    let opt;
    const row={code:'600001',name:'测试',version,day:dates[16],start:dates[17],last:dates[30],kline,
      values:{a_date:dates[5],a_low:9,a_high:10,a_close:10,target:20,trigger_price:11,vol_ratio:2}};
    context.strategyChart(host,row,{},key,{esc:String,num:String,pct:String,computeMA:x=>x,ensureChart:(_,o)=>{opt=o;}});
    assert.ok(opt.series[0].markPoint.data.find(p=>p.name==='次日开盘'));
    const marks=opt.series.at(-1).markLine.data;
    assert.equal(marks[0].xAxis,row.day);
    if(version==='J1'||version==='E1'){
      assert.equal(marks[1].yAxis,150);
      const area=opt.series[0].markArea.data[1];
      assert.equal(area[0].xAxis,dates[6]);
      assert.equal(area[1].xAxis,dates[15]);
      assert.equal(area[1].yAxis,version==='J1'?10.4:11);
      assert.equal(opt.xAxis[0].data.at(-1),row.last);
    } else assert.equal(marks.length,1);
    host.querySelector('.pattern-bar').children[1].click();
    assert.equal(opt.xAxis[0].data.at(-1),row.day);
    assert.ok(!opt.series[0].markPoint.data.find(p=>p.name==='次日开盘'));
  });
}

for(const [key,version] of [['tiger_capture','J2'],['tiger_strategy','E2']]){
  test(version+' 包含首板前 60 根、90 根中间日和次日行情',()=>{
    const all=Array.from({length:190},(_,i)=>new Date(Date.UTC(2025,0,i+1)).toISOString().slice(0,10));
    const payload={dates:all,...Object.fromEntries(['open','high','low','close','volume'].map(k=>[k,all.map((_,i)=>k==='volume'?i+1:10)]))};
    const host=new Element();
    let opt;
    const row={code:'600001',version,day:all[162],start:all[163],last:all[185],kline:payload,
      values:{a_date:all[71],a_low:9,a_high:10,a_close:10,target:20,trigger_price:11,vol_ratio:2}};
    context.strategyChart(host,row,{},key,{esc:String,num:String,pct:String,computeMA:x=>x,ensureChart:(_,o)=>{opt=o;}});
    assert.equal(opt.xAxis[0].data.indexOf(all[71]),60);
    assert.equal(opt.xAxis[0].data.at(-1),row.last);
    assert.equal(opt.series.at(-1).markLine.data[1].yAxis,71);
    assert.equal(opt.series[0].markArea.data[1][0].xAxis,all[72]);
    host.querySelector('.pattern-bar').children[1].click();
    assert.equal(opt.xAxis[0].data.length,152);
    assert.equal(opt.xAxis[0].data.at(-1),row.day);
  });
}

test('三态的箱体不含信号后行情，标出最后 20 日活跃窗口',()=>{
  const host=new Element();
  let opt;
  const d=Array.from({length:72},(_,i)=>new Date(Date.UTC(2026,0,i+1)).toISOString().slice(0,10));
  const k={dates:d,...Object.fromEntries(['open','high','low','close','volume'].map(key=>[key,d.map(()=>10)]))};
  k.high[0]=40;k.high[69]=60;k.high[68]=14;k.low[10]=8;
  const r={day:d[68],code:'600001',name:'测试',version:'V1',kline:k,values:{box60:75,rally_days20:2}};
  context.strategyChart(host,r,{},'conditional_strength',{esc:String,num:String,pct:String,computeMA:x=>x,ensureChart:(_,o)=>{opt=o;}});
  assert.equal(opt.xAxis[0].data[0],d[9]);
  const marks=opt.series[0].markLine.data.filter(x=>x.yAxis!=null);
  assert.deepEqual(Array.from(marks,x=>x.yAxis),[14,8]);
  assert.equal(opt.series[0].markArea.data[0][0].xAxis,d[49]);
});
