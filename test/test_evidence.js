const test=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const context={};
vm.runInNewContext(fs.readFileSync(__dirname+'/../front/templates/evidence.js','utf8'),context);
const api=context.createEvidence({esc:String,table:(cols,rs)=>cols.join('|')+rs.join('|'),tr:r=>r.join('|')});
test('分母区分已观察、已退出和指数可用，0 收益不算盈利',()=>{
  const m=api.metrics([{day:'a',win:true},{day:'b',win:null,net:900},
    {day:'a',win:false,net:0,excess:4},{day:'b',win:false,net:-1,excess:0}]);
  assert.equal(m.signals,4);
  assert.equal(m.n,3);
  assert.equal(m.days,2);
  assert.equal(m.returns,2);
  assert.equal(m.median,-.5);
  assert.equal(m.excess,2);
  assert.equal(m.positive_rate,0);
  assert.equal(api.metrics([]).win,null);
});
test('嵌套参数对照保留关闭、缺失、false 和 0',()=>{
  const html=api.diff({tag:'v1',params:{box:{days:null,peak:0}}},{tag:'v2',params:{box:{days:10,enabled:false}}});
  for(const needle of ['关闭 · null','box.days','未记录','false','|0|'])assert.ok(html.includes(needle));
});
test('历史曲线只纳入一个可核实的数值参数差异',()=>{
  const versions=['v1','v2','v3','v4','v5'].map(tag=>({tag}));
  const make=(days,threshold,algo)=>({筛选:{days,threshold},排序:{算法:algo}});
  const archive={v1:make(10,1,'a'),v2:make(20,1,'a'),v3:make(30,1,'a'),v4:make(50,2,'b'),v5:make(40,null,'a')};
  const result=api.contrasts({archive,versions});
  assert.equal(result.length,1);
  assert.equal(result[0].key,'筛选.days');
  assert.equal(result[0].items.map(r=>r.version.tag).join(','),'v1,v2,v3');
  const source=require('../docs/strategies/parameters.json');
  const real=source.offensive_intraday['pulse-short-20261216'];
  assert.ok(api.contrasts({archive:real,versions:Object.keys(real).map(tag=>({tag}))}).some(g=>g.key==='筛选.turn_max'));
});
test('量价波的硬过滤关闭单列，不能当作零，日榜和三日榜不混算',()=>{
  const archive=require('../docs/strategies/parameters.json').offensive_intraday['pulse-wave-20261221'];
  const groups=api.contrasts({archive,versions:Object.keys(archive).map(tag=>({tag}))});
  const after=groups.find(g=>g.key==='筛选.rules.after_max'&&g.items.some(x=>x.version.tag==='W1'));
  assert.equal(after.items.map(x=>x.version.tag).join(','),'W1c,W1,W1d,W1h');
  assert.equal(after.items.at(-1).value,null);
  const vol=groups.find(g=>g.key==='筛选.rules.volume_min'&&g.items.some(x=>x.version.tag==='W3'));
  assert.equal(vol.items.map(x=>x.version.tag).join(','),'W3i,W3a,W3,W3b');
  assert.equal(vol.items[0].value,0);
});
