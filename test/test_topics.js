const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const ctx={};
vm.runInNewContext(fs.readFileSync(__dirname+'/../front/templates/panorama.js','utf8'),ctx);
const {groups,fine_only}=JSON.parse(fs.readFileSync(__dirname+'/../config/concepts.json'));
const taxonomy={parents:Object.fromEntries(Object.entries(groups).flatMap(([p,items])=>items.map(t=>[t,p]))),fine_only};

test('旧快照用原成员归类，同股多个标签只计一次，未审核标签不显示',()=>{
  const original={industry:'电网设备',concepts:['特高压','电网自动化','特高压','东方财富热股','新标签']};
  const s=ctx.withTopics(original,taxonomy);
  assert.deepEqual([...s.topics],['电力电网']);
  assert.equal(original.concepts.length,5);
  const [top,...other]=ctx.selectionThemes([s,ctx.withTopics({concepts:['电网概念']},taxonomy)]);
  assert.equal(top.name,'电力电网');
  assert.equal(top.count,2);
  assert.equal(other.length,4);
});

test('同名行业、上位概念和细分概念分别过滤，子榜重算占比',()=>{
  const a=ctx.withTopics({industry:'人工智能',concepts:['人工智能']},taxonomy);
  const b=ctx.withTopics({industry:'计算机',concepts:['AI应用']},taxonomy);
  const t=ctx.selectionThemes([a,b],[{name:'人工智能',kind:'上位概念',count:2,members:100,lift:3}]);
  assert.equal(t[0].lift,3);
  assert.equal(new Set(t.filter(x=>x.name==='人工智能').map(x=>x.id)).size,3);
  assert.equal(ctx.selectionThemes([a],t)[0].lift,undefined);
});

test('按主记录恢复原日来源，进攻分时旧单榜不计入双榜覆盖',()=>{
  const row={day:'d',kind:'replay',version:'W1+W3',code:'600000',day_rank:1};
  const tracking={frames:[row,{...row,kind:'history',primary:false},{...row,day:'b',version:'T10'}],
    rows:[row,{...row,kind:'history'},{...row,day:'b',version:'T10'}]};
  const entries=ctx.historyByDay(tracking,['b','d'],{'600000':[]},'W1+W3');
  assert.equal(entries.size,1);
  assert.equal(entries.get('d').length,1);
  assert.equal(entries.get('d')[0],row);
});
