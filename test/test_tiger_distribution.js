// node --test test/test_tiger_distribution.js
// 直接执行 Tiger 页面逻辑，检查档位、逐笔、基准与可卖期联动。
const assert=require('node:assert/strict');
const test=require('node:test');
const vm=require('node:vm');
const fs=require('node:fs');
const path=require('node:path');

class Element {
  constructor(tag='',className='',html=''){Object.assign(this,{tag,className,html});}
  isConnected=true;
  children=[];
  dataset={};
  attr={};
  append(...nodes){this.children.push(...nodes);}
  replaceChildren(...nodes){this.children=nodes;}
  setAttribute(key,val){this.attr[key]=val;}
  getAttribute(key){return this.attr[key];}
  remove(){}
  find(cls){
    if(this.className.split(' ').includes(cls))return this;
    for(const n of this.children){
      const found=n.find(cls);
      if(found)return found;
    }
  }
}
const ctx={innerWidth:1000};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../front/templates/tiger.js'),'utf8'),ctx);

test('60 交易日最高价六档与明细、版本和基准联动',async()=>{
  const j='tiger_capture',e='tiger_strategy';
  const summary={run:'run',strategy:'tiger',comparison:true,horizon:60,years:{2026:{}},start:'2025-01-01',end:'2026-12-18',
    versions:{[j]:'J3',[e]:'E2'},params:{J3:{},J2:{},E2:{}},notes:{},scores:{},labels:{}};
  const prior={...summary,versions:{[j]:'J2',[e]:'E2'}};
  const rows=Array.from({length:6},(_,i)=>({
    code:'60000'+i,name:'档位'+i,version:'E2',day:'2026-03-10',rank:i+1,group_rank:i+1,key:e,
    primary:true,values:{a_date:'2026-02-01'},mature:true,bucket:i,multiple:[1,1.1,1.3,1.6,2.2,3.1][i],
    a_bucket:5,a_multiple:3.5,target:12,a_target:7,win:i>3,a_win:true,sellable_bucket:0,sellable_win:false,
    a_sellable_bucket:1,a_sellable_win:false,sellable_multiple:1,a_sellable_multiple:1.1,
  }));
  const sweeps={J3:[{tag:'J3',factor:'trigger.b_volume_min',points:[]}],E2:[{factor:'anchor.close_rule',points:[]}]};
  const main=new Element(),controls={};
  const fetch=async file=>({'summary.json':summary,'baseline_summary.json':prior,'rows.bin':rows,
    'baseline_rows.bin':rows.slice(0,2),'sweeps.bin':sweeps})[file.split('/').pop()];
  const make=(...args)=>new Element(...args);
  const select=(label,options,value)=>controls[label]=Object.assign(make('select'),{value,options});
  const render=ctx.createTiger({$:()=>main,make,select,pc:String,num:String,fmt:String,esc:String,metric:()=>'',fetchJson:fetch,
    unpack:fetch,search:()=>Object.assign(make('input'),{value:''}),table:(headers,data)=>data.join('|'),tr:data=>data.join(' '),
    evidence:{metrics:()=>({}),plot(){},rowsTable:()=>'',diff:()=>''}});
  await render.report({tiger:summary,strategies:[]});
  const bins=()=>main.find('tiger-bins').children;
  const detail=()=>main.find('tiger-ledger').children[3].innerHTML;
  const change=(field,value)=>{controls[field].value=value;main.find('tiger-controls').oninput();};
  assert.equal(bins().length,6);
  for(let i=0;i<6;i++){
    bins()[i].onclick();
    assert.equal(bins()[i].getAttribute('aria-pressed'),'true');
    assert.match(detail(),new RegExp('档位'+i));
    assert.equal((detail().match(/data-i=/g)||[]).length,1);
  }
  bins()[5].onclick();
  assert.equal((detail().match(/data-i=/g)||[]).length,6);
  change('倍数基准','anchor');
  assert.match(bins()[5].html,/6 笔/);
  bins()[0].onclick();
  assert.equal(detail(),'');
  change('最高价区间','sellable');
  assert.match(bins()[1].html,/6 笔/);
  change('Tiger 原排名','1');
  assert.match(bins()[1].html,/1 笔/);
  change('Tiger 原排名','0');
  change('Tiger 版本','prior');
  assert.match(bins()[1].html,/2 笔/);
  assert.equal(rows[5].bucket,5);
});
