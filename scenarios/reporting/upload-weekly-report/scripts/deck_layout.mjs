// Layout is plain data. addPage can also run in an isolated artifact session.
import {fit, present} from "./weekly_slides.mjs";
const red="#A50909", ink="#252525", muted="#485665", white="#FFFFFF", blue="#4D657E", gray="#E3EAF0";
const dimensions=(left,top,width,height)=>({left,top,width,height});
const lines=(s,limit)=>Array.from(s).reduce((n,c)=>n+(c.charCodeAt(0)<128?0.57:1),0)/limit;

export function layoutPage(page){
  const {project,week,number,font,kind,topic:t}=page;
  const boxes=[],tables=[],edges=[];
  let image;
  function text(name,value,x,y,w,h,pt,bold=false,color=ink,bg=null,center=false){
    if(!value?.trim())throw Error("缺少 "+name);
    const capacity=Math.floor(w/(pt*4/3));
    const limit=Math.max(1,Math.floor(h/(pt*1.63)));
    if(!["Title","Subtitle"].includes(name))fit(value,name,capacity,limit);
    const style={typeface:font,fontSize:pt+"pt",color,bold,insets:0,autoFit:"none",
      alignment:center?"center":"left",verticalAlignment:"middle",wrap:limit>1?"square":"none"};
    boxes.push({name,text:value,position:dimensions(x,y,w,h),style,bg,
      type:name==="Title"?"title":name==="Subtitle"?"subtitle":"body",index:boxes.length});
    return boxes.length-1;
  }
  function heading(title,x,y,w){
    text("Panel heading",title,x,y,w,39,14.5,true,white,red,true);
  }
  function table(values,x,y,width,height,weights,options={}){
    const rowHeight=height/values.length, pt=options.pt||13;
    for(const [i,row] of values.entries()){
      if(row.length!==weights.length)throw Error("表格列数不一致");
      for(const [j,cell] of row.entries()){
        const room=Math.floor((weights[j]*width-16)/(pt*4/3));
        fit(cell,"第 "+number+" 页表格第 "+(i+1)+" 行 "+(j+1)+" 列",room,Math.max(1,Math.floor((rowHeight-4)/(pt*1.7))));
      }
    }
    tables.push({values,...dimensions(x,y,width,height),weights,pt,...options});
  }
  function header(title) {
    const pt=lines(title,42)>1?19:21;
    fit(title,"第 "+number+" 页标题",Math.floor(1200/(pt*4/3)));
    text("Title",title,36,9,1208,57,pt,true,red);
    text("页脚",number+"     "+project+"      "+week,38,672,1204,30,11,false,muted);
  }
  if(kind==="cover"){
    text("Title",project+"技术周报",74,183,1132,103,36,true,red);
    text("报告周",week,76,313,1114,56,21,true,muted);
    text("本周重点",page.lead,76,416,1128,128,22,true);
  }else if(kind==="summary"||kind==="progress"){
    header(page.title);
    const arr=page.topics;
    const summary=kind==="summary";
    const columns=summary?["技术优化项","核心做法","实测结果或验证状态"]:["技术优化项","开发进展","关键问题","求助或下一步"];
    const keep=v=>present(v)?v.replace(/[。.]$/,""):"";
    const data=arr.map(r=>summary?[r.topic,r.action,r.result]:[r.topic,keep(r.progress),keep(r.issue),
      keep(r.ask)||keep(r.next)]);
    const active=columns.map((_,j)=>j).filter(j=>data.some(row=>row[j]));
    if(active.length<2)throw Error("开发进展页缺少已核实的进展、问题或计划");
    const weights=active.map(j=>j===0?0.21:0.79/(active.length-1));
    const highlights=arr.filter(r=>summary?present(r.issue):present(r.ask)&&present(r.next)).slice(0,2);
    const bottom=highlights.length;
    const h=Math.min(bottom?432:531,160+data.length*94);
    const top=100;
    table([columns,...data].map(row=>active.map(j=>row[j]||"—")),34,top,1212,h,weights,
      {pt:data.length>5?12.5:14,redHeader:true});
    highlights.forEach((r,i)=>{
      const x=40+i*610,w=bottom===1?1190:582;
      const subject=summary?"关键问题　":"后续验证　";
      text("结论标题",subject+r.topic,x,top+h+14,w,39,15,true,red);
      text("说明",summary?r.issue:r.next,x,top+h+55,w,64,13.5);
    });
  }else{
    header(t.title);
    text("Subtitle",t.principle,38,81,1204,64,15,false,muted);
    const v=t.visual, flow=v.type==="flow";
    const node=(s,x,y,w,h,color=blue)=>text("原理图 "+s,s,x,y,w,h,14,true,color===gray?ink:white,color,true);
    const link=(a,b,elbow=false)=>edges.push({a,b,elbow});
    const facts=[["开发进展",t.progress],["关键问题",t.issue],["求助项",t.ask],["下一步",t.next]]
      .filter(([,value])=>present(value));
    function evidence(x,y,w,h,entries=facts){
      const c=t.compare;
      if(c){
        heading(c.scope+"（"+c.unit+"）",x,y,w);
        const rows=[c.head,...c.pairs.map(p=>p.cells)];
        table(rows,x,y+47,w,Math.min(h-47,rows.length*61),[0.25,0.24,0.24,0.27],
          {pt:12.5,signs:c.pairs.map(p=>p.sign)});
      }else if(entries.length){
        const count=entries.length, line=Math.min(104,h/count);
        const inline=line<92;
        entries.forEach(([label,value],i)=>{
          if(inline){
            text("Panel heading",label,x,y+i*line,94,line-4,13.5,true,red);
            text(label+"正文",value,x+102,y+i*line,w-102,line-4,13);
          }else{
            text("Panel heading",label,x,y+i*line,w,30,14,true,red);
            text(label+"正文",value,x,y+i*line+30,w,line-31,13.5);
          }
        });
      }else{
        text("Panel heading","本次验证范围",x,y,w,42,16,true,red);
        text("验证说明",t.result,x,y+50,w,h-58,16);
      }
    }
    if(flow){
      heading(v.heading,34,154,1212);
      const n=v.items.length,w=(1212-(n-1)*60)/n;
      let prev;
      v.items.forEach((s,i)=>{
        const id=node(s,34+i*(w+60),213,w,73,i===(v.emphasize??1)?red:blue);
        if(i)link(prev,id);
        prev=id;
      });
      text("图解",v.caption,38,295,1204,53,14,false,muted);
      if(!t.compare&&!t.insight){
        const middle=Math.ceil(facts.length/2);
        evidence(34,362,middle>1||facts.length===2?592:1212,288,facts.slice(0,middle));
        if(middle<facts.length)evidence(655,362,590,288,facts.slice(middle));
      }else evidence(34,362,592,288);
    }else{
      heading(v.heading,34,154,588);
      if(v.type==="image"){
        image={alt:v.alt,file:v.file,position:dimensions(36,203,584,t.insight||t.compare?215:280)};
      }else{
        const centers=v.items.length===2?[263,374]:[236,319,402];
        if(v.type==="merge"){
          const op=node(v.operation,249,282,151,74,red);
          link(op,node(v.result,471,282,151,74));
          v.items.forEach((s,i)=>link(node(s,34,centers[i]-31,151,62),op,centers[i]!==319));
        }else{
          const start=node(v.source,34,282,151,74);
          v.items.forEach(([test,end],i)=>{
            const y=centers[i]-31,mid=node(test,252,y,151,62,gray);
            link(start,mid,centers[i]!==319);
            link(mid,node(end,471,y,151,62,i===v.emphasize?red:blue));
          });
        }
      }
      const y=v.type==="image"&&!t.insight&&!t.compare?497:445;
      text("图解",v.caption,37,y,584,68,14,false,muted);
      evidence(654,154,592,t.insight||t.compare?359:484);
    }
    // No obligatory footer list. Keep a distinct finding or a concrete decision.
    const focus=facts.find(([name])=>name==="关键问题")||facts[0];
    const callout=t.insight||(t.compare&&focus?{title:t.topic+"　"+focus[0],body:focus[1]}:null);
    if(callout){
      const extra=callout.table;
      const x=flow?658:37,y=flow?360:527,w=flow||extra?582:1200;
      if(extra){
        const n=extra[0].length;
        const width=flow?588:592;
        table(extra,654,flow?517:525,width,128,Array(n).fill(1/n),{pt:12.5});
      }
      text("结论标题",callout.title,x,y,w,flow?60:40,15,true,red);
      text("补充证据",callout.body,x,y+(flow?65:44),w,flow?(extra?85:102):75,14);
      if(flow&&!extra&&t.compare&&present(t.ask)&&callout.body!==t.ask)
        text("评审求助","求助　"+t.ask,658,544,582,89,14,true,red);
    }
  }
  return {kind,boxes,tables,edges,image,number};
}

// No external bindings: Artifact Session can serialize this function directly.
export function addPage({presentation,input}){
  const {layout:p,notes,slots,blankIndex,picture}=input;
  if(!notes||!p?.boxes?.length||p.image&&!picture)throw Error("缺少页面、备注或指定图片");
  const no={style:"solid",width:0,fill:"none"};
  const blank=Number.isInteger(blankIndex)?presentation.slides.getItem(blankIndex):null;
  if(blank&&[blank.shapes,blank.charts,blank.images,blank.tables].some(group=>group.items.length))
    throw Error("目标页已有内容");
  const s=blank||presentation.slides.add(slots?{layoutId:slots.layoutId}:{});
  s.size={width:1280,height:720};
  s.background.fill="#FFFFFF";
  if(p.kind!=="cover")s.shapes.add({name:"标题分隔线",geometry:"rect",
    position:{left:0,top:73,width:1280,height:1.5},line:no,fill:"#B40000"});
  const boxes=p.boxes.map(b=>{
    if(slots&&slots.items[b.index])return slots.fill(s,slots.items[b.index],b.text);
    const z=s.shapes.add({name:b.name,geometry:b.bg?"rect":"textbox",position:b.position,fill:b.bg||"none",line:no});
    z.text=b.text;z.text.style=b.style;return z;
  });
  for(const e of p.edges)s.shapes.connect(boxes[e.a],boxes[e.b],{fromSide:"right",toSide:"left",
    kind:e.elbow?"elbow":"straight",line:{style:"solid",width:2,fill:"#4D657E"},tail:{type:"triangle",width:"med",length:"med"}});
  if(p.image)s.images.add({...picture,alt:p.image.alt,position:p.image.position,fit:"contain"});
  for(const spec of p.tables){
    const {values,left,top,width,height,weights,signs,pt,redHeader}=spec;
    const table=s.tables.add({rows:values.length,columns:weights.length,values,left,top,width,height,
      columnWidths:weights.map(a=>a*width)});
    table.styleOptions={headerRow:false,bandedRows:false,firstColumn:false,lastColumn:false,bandedColumns:false,totalRow:false};
    const line={style:"solid",width:0.65,fill:"#D8D8D8"};
    for(const [i,row] of values.entries()){
      table.rows[i].height=height/values.length;
      for(const [j]of row.entries()){
        const c=table.getCell(i,j),diff=signs&&i>0&&j===3?signs[i-1]:0;
        const color=!i&&redHeader?"#FFFFFF":diff>0?"#00665D":diff<0||redHeader&&j===0?"#AE1111":"#242424";
        c.fill=!i?(redHeader?"#970400":"#F1F3F5"):diff>0?"#E6F4F0":diff<0?"#FDE8E7":"#FFFFFF";
        c.margins={left:8,right:8,top:2,bottom:2};c.borders={left:no,right:no,top:line,bottom:line};
        c.text.style={typeface:p.boxes[0].style.typeface,fontSize:pt+"pt",color,
          bold:!i||!!diff||!!redHeader&&j===0,alignment:signs&&j?"right":"left",verticalAlignment:"middle",insets:0,wrap:"square",autoFit:"none"};
      }
    }
  }
  s.speakerNotes.text=notes;return {id:s.id,number:p.number};
}
