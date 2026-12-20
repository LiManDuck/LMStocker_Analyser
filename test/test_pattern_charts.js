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
