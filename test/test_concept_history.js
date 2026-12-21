const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const ctx = {};
vm.runInNewContext(fs.readFileSync(__dirname + '/../front/templates/concept_history.js','utf8'),ctx);
const data = {
  concepts:{'甲':{codes:['300001','600002','000003','688004']}},
  stocks:{'300001':['首股',[null,8]],'600002':['沪股',[0,-2]],'000003':['深股',[-2,-2]],'688004':['测试',[9,null]]}
};
function codes(...args) {
  return Array.from(ctx.conceptStocks(data,'甲',...args), r => r.code);
}
test('点击另一天后按当日涨幅降序，平盘保留，缺数据排在下跌股后面',()=>{
  assert.deepEqual(codes(0,false,''),['688004','600002','000003','300001']);
  assert.deepEqual(codes(1,false,''),['300001','000003','600002','688004']);
  assert.equal(data.concepts['甲'].codes[0],'300001');
});
test('主板筛选、代码和中文名检索不改变原始名单',()=>{
  assert.deepEqual(codes(1,true,''),['000003','600002']);
  assert.deepEqual(codes(1,false,' 首 '),['300001']);
  assert.deepEqual(codes(0,false,'688'),['688004']);
  assert.deepEqual(codes(0,true,'688'),[]);
});
