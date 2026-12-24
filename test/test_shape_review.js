const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const review = require('../docs/research/shape-review-20261224/r2/review.json');
const ctx={};
vm.runInNewContext(fs.readFileSync(require.resolve('../front/templates/shape_review.js'),'utf8'),ctx);

test('严格条件不混入超限样本，缺结果留空',()=>{
  const {exact,nearby,other}=ctx.shapeCases(review,120,2);
  assert.equal(exact.length,review.stats.strict);
  assert.equal(nearby.length,3);
  assert.equal(other.length,7);
  assert.equal(nearby[0].row.code,'002387');
  assert.equal(ctx.shapeStats(exact,5).mean,null);
  assert.equal(ctx.shapeStats(exact,5).win,null);
  assert.equal(ctx.shapeCases(review,120,5).exact.length,1);
  assert.equal(ctx.shapeCases(review,120,10).exact.length,3);
  assert.equal(ctx.shapeCases(review,120,10).exact.some(x=>x.row.peak<=120),false);
});
test('恰好2%可入选，上午的拉升不可入选',()=>{
  const item={cap:1000,legs:[{start:120,lo:960,hi:980}],peak:150};
  const a=ctx.shapeCases({rows:[item,{...item,legs:[{start:119,lo:960,hi:980}],peak:120}]},120,2,30);
  assert.equal(a.exact.length,1);
  assert.equal(a.nearby.length,0);
});
test('胜率只计成熟净收益并按相同区间比较',()=>{
  const rows=[1,3,-1,null].map(net=>({row:{results:[{}, {net,bench:1}]}}));
  const stat=ctx.shapeStats(rows,2);
  assert.equal(stat.n,3); assert.equal(stat.wins,2);
  assert.equal(stat.mean,1); assert.equal(stat.median,1);
  assert.equal(stat.excess,0);
});

test('按确认日收盘对齐，日 K 价格由分转元，涨跌与扣费回测分开',()=>{
  const paths=require('../docs/research/shape-review-20261224/r2/paths.json');
  const cases=ctx.shapeCases(review,120,2).nearby;
  const expected=[['-3.89','-1.11','-1.25'],['10.00','12.60','-6.05'],['-9.56','-24.74','-13.82']];
  cases.forEach(({row:r},i)=>{
    const row={...r,candles:r.candles.slice(0,32).concat(paths[r.code+'@'+r.date])};
    const path=ctx.shapePath(row), stock=ctx.shapeStock({row},'R2',5);
    assert.equal(path[0].change,0);
    assert.deepEqual([1,5,20].map(n=>path[n].change.toFixed(2)),expected[i]);
    assert.equal(stock.kline.open[32],r.entry/100);
    assert.equal(stock.kline.close[31],r.close/100);
    assert.equal(stock.kline.volume[30],r.candles[30][5]);
    assert.equal(stock.exit_date,path[5].date);
    assert.notEqual(path[5].change.toFixed(2),r.results[4].net.toFixed(2));
    row.candles[33]=[row.candles[33][0]];
    assert.equal(ctx.shapePath(row).length,2);
  });
});
