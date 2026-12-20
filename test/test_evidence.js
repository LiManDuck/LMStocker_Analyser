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
