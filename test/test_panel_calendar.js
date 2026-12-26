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

test('放量急拉默认按信号日去涨停，切换可恢复原始排名及空选日',()=>{
  const meta={name:'volume_rally',selection_date:'b',selection_count:2,sealed_by_day:{a:['600001'],b:['600002']}};
  const data={frames:[{day:'a',kind:'history',count:1},{day:'b',kind:'replay',count:2}],
    rows:[{day:'a',kind:'history',code:'600001',rank:1},{day:'b',kind:'replay',code:'600002',rank:1},
      {day:'b',kind:'replay',code:'600001',rank:2}]};
  let box;
  const dom={createElement:tag=>{
    const el={append(){}};
    if(tag==='input')box=el;
    return el;
  }};
  const local={document:dom};
  vm.runInNewContext(fs.readFileSync(__dirname+'/../front/templates/desk.js','utf8'),local);
  const view=local.createRallyView(()=>{});
  view.control(meta,{append(){}},()=>{});
  assert.equal(box.checked,true);
  assert.equal(view.count(meta),1);
  const subset=view.tracking(meta,data);
  assert.deepEqual(subset.rows,[data.rows[2]]);
  assert.deepEqual(subset.frames.map(f=>f.count),[0,1]);
  assert.equal(view.tracking({...meta,name:'bottom_surge'},data),data);
  const codes=[{code:'600001',hits:{a:1,b:1}},{code:'600002',hits:{b:1}}];
  const changes=view.changes(meta,codes);
  assert.equal(changes.length,1);
  assert.deepEqual(Object.keys(changes[0].hits),['b']);
  box.checked=false;box.onchange();
  assert.equal(view.count(meta),2);
  assert.equal(view.tracking(meta,data),data);
  assert.equal(data.rows.length,3);
  assert.equal(view.changes(meta,codes),codes);
  assert.deepEqual(Object.keys(codes[0].hits),['a','b']);
  assert.equal(local.createRallyView(()=>{}).count(meta),1);
});
