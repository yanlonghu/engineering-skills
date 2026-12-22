// Plain-data planner shared by local export and live sessions.
function required(value, key) {
  if (typeof value !== "string" || !value.trim()) throw Error("请核实或补充「" + key + "」");
  return value.trim();
}
function units(s) {
  return Array.from(s).reduce((n,c) => n + (/^[\x00-\x7f]$/.test(c) ? 0.61 : 1), 0);
}
export function fit(s, key, width, maxLines = 1) {
  const lines = s.split("\n").reduce((n,v)=>n+Math.max(1,Math.ceil(units(v)/width)),0);
  if (lines > maxLines) throw Error(key+"过长，请保留关键信息，把细节移到讲者备注。");
}
function heading(s, label) {
  required(s,label);
  if (/[。.]$/.test(s.trim())) throw Error(label+"末尾请去掉句号");
}
function visualCheck(v) {
  if (!v || !["merge","branch","flow","image"].includes(v.type))
    throw Error("需提供可核实的原理图，支持 flow、merge、branch 或 image");
  heading(v.heading,"图标题");
  fit(v.heading,"图标题",27);
  fit(required(v.caption,"图解"),"图解",30,2);
  if (v.type==="image") {
    required(v.alt,"图片说明");
    required(v.file,"已获授权的本地图片文件名");
    if (/[\\/:]/.test(v.file) || !/\.(png|jpe?g)$/i.test(v.file) || v.file.startsWith("."))
      throw Error("图片只允许素材目录中的 PNG 或 JPEG 文件名");
    return;
  }
  function tag(s) {fit(required(s,"图中节点"),"图中节点",6,2)}
  const count = v.items?.length;
  if (!Array.isArray(v.items) || count<2 || count>(v.type==="flow"?4:3))
    throw Error("原理图需要 2 至 3 个分支或输入，流程图可放 4 步");
  if (v.emphasize !== undefined && (!Number.isInteger(v.emphasize) || v.emphasize<0 || v.emphasize>=count))
    throw Error("强调节点编号应从 0 开始，且不能超出实际节点数。");
  if (v.type === "branch") {
    tag(v.source);
    for(const pair of v.items) {
      if (!Array.isArray(pair) || pair.length!==2) throw Error("每个分支需有条件和处理结果");
      pair.forEach(tag);
    }
  } else {
    v.items.forEach(tag);
    if (v.type === "merge") { tag(v.operation); tag(v.result); }
  }
}

export function present(s) {
  return typeof s==="string" && s.trim() && !/^(?:暂无|待确认|上周进展待确认|后续计划待确认|无)[。.]?$/.test(s.trim());
}

// A row is one matched pair. Never compare adjacent cases or combine unrelated runs.
function comparison(m) {
  for(const k of ["scope","unit","baseline","candidate","source"]) required(m[k],k);
  const {better,digits=2,tolerance=0,rows}=m;
  if(!["lower","higher"].includes(better) || !Number.isInteger(digits) || digits<0 || digits>5 ||
      !Number.isFinite(tolerance) || tolerance<0 || m.baseline.trim()===m.candidate.trim())
    throw Error("核对基线、方案、指标方向、精度和持平阈值");
  if(!Array.isArray(rows)||!rows.length||rows.length>6) throw Error("选取 1–6 组可比样本，保留回退条件");
  const labels=new Set();
  const pairs=rows.map(row=>{
    if(!Array.isArray(row)||row.length!==3) throw Error("每一行需要条件、基线和候选实测值");
    const [raw,a,b]=row, label=required(raw,"条件");
    if(labels.has(label)||![a,b,b-a].every(Number.isFinite)) throw Error("条件重复或实测值无效");
    labels.add(label);
    const delta=(better==="lower"?a-b:b-a);
    const fuzz=Number.EPSILON*Math.max(Math.abs(a),Math.abs(b));
    const sign=Math.abs(delta)<=tolerance+(tolerance?fuzz:0)?0:Math.sign(delta);
    const value=Math.abs(delta).toFixed(digits);
    if(sign && (Number(value)===0 || a.toFixed(digits)===b.toFixed(digits))) throw Error("差值显示为零，请提高精度或提供有依据的持平阈值");
    const outcome=sign===0?"持平":(sign>0?"改善 ":"回退 ")+value;
    return {label,sign,magnitude:Math.abs(delta),outcome,cells:[label,a.toFixed(digits),b.toFixed(digits),outcome]};
  });
  // Prefer the strongest case in each direction, not the last row.
  const bySign=new Map();
  for (const pair of pairs) {
    const best=bySign.get(pair.sign);
    if(!best||pair.magnitude>best.magnitude)bySign.set(pair.sign,pair);
  }
  const examples=bySign.has(1)&&bySign.has(-1)?[bySign.get(1),bySign.get(-1)]:[...bySign.values()];
  const result=examples.map(p=>p.label+" "+p.outcome+(p.sign?" "+m.unit:"")).join("，");
  return {result,scope:m.scope,unit:m.unit,pairs,head:["条件",m.baseline,m.candidate,"相对基线"],
    note:m.source+"（"+m.scope+"，"+m.unit+"，数值越"+(better==="lower"?"低":"高")+"越好，持平阈值 "+tolerance+"）"};
}

function prCounts(pulls) {
  if(pulls==null) return "";
  if(!Array.isArray(pulls)) throw Error("pulls 必须为逐项 PR 记录");
  const unique=new Map();
  for(const p of pulls) {
    const id=required(p.repo,"仓库").toLowerCase()+"#"+p.number;
    if(!Number.isSafeInteger(p.number)||p.number<1||typeof p.opened!=="boolean"||
       typeof p.merged!=="boolean"||!(p.opened||p.merged)) throw Error("请核对统计周期内新建或合并的 PR");
    const seen=unique.get(id);
    if(seen&&(seen.opened!==p.opened||seen.merged!==p.merged)) throw Error("PR 状态冲突 "+id);
    unique.set(id,p);
  }
  const list=[...unique.values()], created=list.filter(p=>p.opened).length;
  const merged=list.filter(p=>p.merged).length, carry=list.filter(p=>!p.opened).length;
  return "新建 "+created+" 个 PR，合并 "+merged+" 个（含跨周 "+carry+" 个），本周新建中还有 "+(created-merged+carry)+" 个待合并";
}

export function prepare(brief) {
  const {project,week,topics,rows={},excluded={}}=brief;
  required(project,"项目");required(week,"报告周");fit(project+"    "+week,"项目和日期",66);
  if(!Array.isArray(brief.omit??[]))throw Error("omit 应为排除名称数组");
  if(!Array.isArray(topics)||!topics.length)throw Error("请提供主要技术点");
  const seen=new Set(),refs=new Set(),ready=[];
  const omit=(brief.omit||[]).map(k=>required(k,"排除项").toLowerCase());
  for(const r of Object.keys(excluded)){
    if(!Object.hasOwn(rows,r))throw Error("排除行不存在 "+r);
    required(excluded[r],"排除理由");
  }
  for(const item of topics){
    const topic=required(item.topic,"技术点"),key=topic.toLowerCase();
    if(omit.includes(key))continue;
    if(seen.has(key))throw Error("同一技术点合并到一页 "+topic);
    seen.add(key);
    try {
      const t={...item,topic,project,week};
      if(!Array.isArray(t.refs))throw Error("需列明关联原稿行");
      const sources=[];
      for(const r of t.refs){
        if(!/^[SP]\d+$/.test(r)||!Object.hasOwn(rows,r)||Object.hasOwn(excluded,r))
          throw Error("原文行不存在或已排除 "+r);
        refs.add(r);
        const row=rows[r];
        sources.push((r[0]==="S"?"上周总结":"本周计划")+"第 "+r.slice(1)+" 条，"+
          [row.direction,row.task,row.result].map(v=>required(v,r)).join("，"));
      }
      if(t.progressSource)sources.push(required(t.progressSource,"进展来源"));
      if(t.sources!==undefined&&!Array.isArray(t.sources))throw Error("sources 应为数组");
      for(const s of t.sources||[])sources.push(required(s,"来源"));
      for(const [k,fallback] of [["progress","上周进展待确认"],["issue","待确认"],["ask","待确认"],["next","后续计划待确认"]]){
        t[k]=t[k]?.trim()||fallback;fit(t[k],k,19,2);
      }
      const planned=t.refs.length&&!t.refs.some(r=>r.startsWith("S"))&&!t.progressSource;
      if(planned&&(present(t.progress)||t.metric||t.conclusion))throw Error("计划行不能证明成果，请提供 progressSource");
      fit(required(t.principle,"技术原理"),"技术原理",56,2);
      visualCheck(t.visual);
      delete t.compare;
      if(t.metric){
        t.compare=comparison(t.metric);sources.push(t.compare.note);
        if(t.conclusion||t.title)throw Error("量化页请只填 action，标题和收益由对照表生成");
      }
      if(!sources.length)throw Error("需提供原稿或补充证据");
      // Keep reading 4.3 briefs with a standalone title.
      if(t.action!==undefined||t.compare){
        t.action=required(t.action,"核心功能");
        t.result=t.compare?.result||required(t.conclusion,"实测结果或验证状态");
        t.title=[topic,t.action,t.result].join("　");
      }else{
        heading(t.title,"标题");
        t.action=t.title;
        t.result=(present(t.progress)?t.progress:planned?"仅有计划":t.visual.caption).replace(/[。.]$/,"");
      }
      heading(t.title,"标题");fit(t.title,"标题",47);
      if(t.insight){
        const {title,body,source}=t.insight;
        heading(title,"补充结论");fit(title,"补充结论",50);
        fit(required(body,"补充依据"),"补充依据",62,2);
        if([t.title,t.principle,t.visual.caption,t.progress,t.issue,t.ask,t.next].includes(body.trim()))
          throw Error("底部应提供新的证据，重复段落可移除");
        if(t.insight.table){
          const table=t.insight.table;
          if(!Array.isArray(table)||table.length<2||table.length>4||!Array.isArray(table[0])||
              table[0].length<2||table[0].length>4||table.some(r=>!Array.isArray(r)||r.length!==table[0].length))
            throw Error("补充表需要表头和 1–3 行等宽数据，支持 2–4 列");
          for(const row of table)for(const value of row)required(value,"补充表单元格");
        }
        sources.push(required(source,"补充结论来源"));
      }
      const cues=[required(t.cue,"讲解提示")];
      if(t.compare||t.insight){
        for(const [k,name] of [["progress","进展"],["issue","问题"],["ask","求助"],["next","下一步"]]){
          if(present(t[k]))cues.push(name+"　"+t[k]);
        }
      }
      if(t.details!==undefined&&!Array.isArray(t.details))throw Error("details 应为数组");
      if(t.details)for(const line of t.details)cues.push(required(line,"备注"));
      t.noteInput={cues,sources:[...new Set(sources)]};
      ready.push(t);
    }catch(e){throw Error(topic+"："+e.message)}
  }
  const missing=Object.keys(rows).filter(k=>!refs.has(k)&&!Object.hasOwn(excluded,k));
  if(missing.length)throw Error("未归类原文，请合并或注明排除理由 "+missing.join(", "));
  if(!ready.length)throw Error("没有可汇报的技术点");
  return ready;
}

export function planDeck(brief){
  const topics=prepare(brief), pages=[];
  const {project,week,font="PingFang SC"}=brief;
  const summaries=topics.filter(t=>t.overview!==false);
  const sources=list=>[...new Set(list.flatMap(t=>t.noteInput.sources))];
  for(const k of ["techOnly","noCoverRequest"])
    if(brief[k])required(brief[k],"用户的页序要求");
  if(!brief.techOnly){
    if(!summaries.length||summaries.length>8)throw Error("请用 overview 选出 1–8 个主要方向放在同一页");
    const lead=required(brief.lead||summaries[0].topic+"　"+summaries[0].result,"总结重点").replace(/[。.]$/,"");
    const counts=prCounts(brief.pulls);
    if(counts)required(brief.pullSource,"PR 统计依据");
    const noteInput={cues:[brief.summaryCue||summaries[0].cue],sources:sources(summaries)};
    if(!brief.noCoverRequest)pages.push({kind:"cover",lead,noteInput});
    pages.push({kind:"summary",title:"本周总结　"+lead,topics:summaries,noteInput});
    for(let i=0;i<topics.length;i+=7){
      const list=topics.slice(i,i+7);
      const issue=list.find(t=>present(t.ask))?.ask;
      const title="本周开发进展"+(i?"（续）":"")+(counts?"　"+counts:"");
      pages.push({kind:"progress",title,topics:list,
        noteInput:{cues:[issue||list[0].cue],sources:[...sources(list),...(counts?[brief.pullSource]:[])]}});
    }
  }
  for(const t of topics)pages.push({kind:"topic",title:t.title,topic:t,noteInput:t.noteInput});
  const output=pages.map((p,i)=>({...p,number:i+1,project,week,font:required(font,"字体")}));
  const strings=[];
  JSON.stringify(output,(_,x)=>{if(typeof x==="string")strings.push(x.toLowerCase());return x});
  const display=strings.join("\n");
  for(const name of brief.omit||[]){
    if(display.includes(name.trim().toLowerCase()))throw Error("请清理被排除技术点的交叉引用 "+name);
  }
  return output;
}
