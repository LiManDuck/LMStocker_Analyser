const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const context={};
vm.runInNewContext(fs.readFileSync(__dirname+'/../front/templates/desk.js','utf8'),context);

test('自然周从星期一开始，跨月份和年份仍按同一周筛选',()=>{
  assert.equal(context.mondayOf('2026-12-18'),'2026-12-14');
  assert.equal(context.mondayOf('2026-12-20'),'2026-12-14');
  assert.equal(context.mondayOf('2027-01-01'),'2026-12-28');
  assert.equal(context.mondayOf('2027-01-04'),'2027-01-04');
});

test('近期封板条件默认不限制且明确给出五日和十日',()=>{
  const filter=context.sealFilter((name,choices,value)=>({name,choices,value}));
  assert.equal(filter.value,'');
  assert.deepEqual(Array.from(filter.choices,([key])=>key),['','5','10']);
});
