// Run with Node 20+; uses only the synthetic example in the public skill.
import assert from "node:assert/strict";
import fs from "node:fs";
import {planDeck} from "../scenarios/reporting/upload-weekly-report/scripts/weekly_slides.mjs";
import {layoutPage} from "../scenarios/reporting/upload-weekly-report/scripts/deck_layout.mjs";

const source=new URL("../scenarios/reporting/upload-weekly-report/references/ppt.md",import.meta.url);
const brief=JSON.parse(fs.readFileSync(source,"utf8").split("```json\n")[1].split("\n```")[0]);
function run(modify=()=>{}){
  const b=structuredClone(brief);
  modify(b,b.topics[0]);
  const pages=planDeck(b);
  return {pages,layouts:pages.map(layoutPage)};
}
const {pages,layouts}=run();
assert.deepEqual(pages.map(p=>p.kind),["cover","summary","progress","topic"]);
assert.equal(layouts[3].edges.length,2);
assert.equal(layouts[3].tables.length,2);
assert.equal(layouts[3].tables[0].values[2][3],"回退 2.0");
assert.equal(pages[3].topic.result,layouts[1].tables[0].values[1][2]);
assert.ok(pages[3].title.endsWith(pages[3].topic.result));
assert.ok(layouts[2].tables[0].values[1].includes(brief.topics[0].ask.replace(/。$/,"")));
assert.deepEqual(run((b,t)=>{t.metric.better="higher"}).pages[3].topic.compare.pairs.map(x=>x.sign),[-1,1]);
assert.equal(run((b,t)=>{t.metric.tolerance=2}).pages[3].topic.compare.pairs[1].sign,0);
assert.equal(run(b=>{b.techOnly="仅技术页"}).pages.length,1);
assert.equal(run(b=>{b.noCoverRequest="去掉封面"}).pages[0].kind,"summary");
const created={repo:"demo/test",number:7,opened:true,merged:false};
const old={repo:"demo/test",number:8,opened:false,merged:true};
const pr=run(b=>{b.pulls=[created,created,old];b.pullSource="匿名事件记录"}).pages[2];
assert.ok(pr.title.includes("新建 1 个 PR，合并 1 个（含跨周 1 个）"));
const removed=run((b,t)=>{b.topics.push({...t,topic:"撤回项"});b.omit=["撤回项"]});
assert.ok(!JSON.stringify(removed).includes("撤回项"));
for(const mutate of [
  (b,t)=>{t.metric.rows[0][1]=null},
  (b,t)=>{t.metric.rows[0]=["小批量",1,1.001]},
  (b,t)=>{t.metric.better="unknown"},
  (b,t)=>{t.visual.emphasize=6},
  (b,t)=>{t.title="旧版结果"},
  (b,t)=>{t.insight.body=t.principle},
  (b,t)=>{t.refs=["P1"];b.rows={P1:{direction:"性能",task:"复测",result:"缩短耗时"}}},
  (b,t)=>{b.omit=["撤回项"];t.details=["撤回项在旧备注中"]},
  b=>{b.pulls=[created,{...created,merged:true}];b.pullSource="来源"},
  b=>{b.topics.push(b.topics[0])}
])assert.throws(()=>run(mutate));
const many=run((b,t)=>{
  b.topics=Array.from({length:9},(_,i)=>({...t,topic:"案例"+(i+1),overview:i<6}));
});
assert.equal(many.pages.filter(p=>p.kind==="summary").length,1);
assert.equal(many.pages.filter(p=>p.kind==="progress").length,2);
assert.equal(many.pages.filter(p=>p.kind==="topic").length,9);
assert.equal(many.layouts[1].tables[0].values.length,7);
assert.deepEqual(many.pages.map(p=>p.number),Array.from({length:13},(_,i)=>i+1));
assert.throws(()=>run((b,t)=>{t.insight.table[1].pop()}));
assert.throws(()=>run((b,t)=>{t.metric.rows[1][0]=t.metric.rows[0][0]}));

const legacy=run((b,t)=>{
  delete t.metric;
  delete t.insight;
  delete t.action;
  t.title="合并发送以减少请求数量";
});
assert.equal(legacy.layouts[3].boxes.filter(x=>x.text===brief.topics[0].progress).length,1);
