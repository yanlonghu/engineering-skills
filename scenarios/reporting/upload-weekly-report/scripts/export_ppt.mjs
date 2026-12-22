// Local PowerPoint output for hosts with the Presentations runtime and local file support.
import { constants } from "node:fs";
import fs from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";
import {planDeck} from "./weekly_slides.mjs";
import {layoutPage,addPage} from "./deck_layout.mjs";

async function main() {
  const [file, output, mediaDir, ...extra] = process.argv.slice(2);
  if (!file || !output || extra.length || (output!=="--check" && !/\.pptx$/i.test(output)))
    throw Error("用法：node export_ppt.mjs 内容.json 输出.pptx [图片目录]，仅检查内容可将输出位置改为 --check");
  const brief = JSON.parse(await fs.readFile(file,"utf8"));
  const pages=planDeck(brief), layouts=pages.map(layoutPage);
  const topics=pages.filter(p=>p.kind==="topic").map(p=>p.topic);
  const images = new Map();
  for (const t of topics.filter(t=>t.visual.type==="image")) {
    const v=t.visual;
    if(!mediaDir) throw Error("请指定本人明确提供的图片目录。");
    const p=path.resolve(mediaDir,v.file);
    if(!(await fs.lstat(p)).isFile()) throw Error("图片应是普通文件，不接受链接。");
    const data=await fs.readFile(p);
    const isPNG=/\.png$/i.test(p);
    if(!data.subarray(0,isPNG?8:3).equals(Buffer.from(isPNG?"89504e470d0a1a0a":"ffd8ff","hex")))
      throw Error("图片格式不匹配："+v.file);
    images.set(t.topic,{blob:data,contentType:isPNG?"image/png":"image/jpeg"});
  }
  console.log("已核对 "+topics.length+" 个主要技术点，共 "+pages.length+" 页。");
  if (output==="--check") return;
  const dir=process.env.PRESENTATIONS_SKILL_DIR, python=process.env.RUNTIME_PYTHON;
  if(!dir || !path.isAbsolute(dir) || !python || !path.isAbsolute(python))
    throw Error("本地导出需要 Presentations 运行时。请按 references/ppt.md 取得运行时路径。");
  const tool=name=>path.join(dir,"container_tools",name);
  const load=name=>import(pathToFileURL(tool(name)).href);
  const {importRuntimeModule} = await load("runtime_helpers.mjs");
  const {Presentation,PresentationFile,FileBlob}=await importRuntimeModule("@oai/artifact-tool");
  const {defineLayoutSlot,fillLayoutSlot}=await load("native_layout_slots.mjs");
  const {makeSpeakerNotesParagraphs,finalizePresentation}=await load("artifact_tool_utils.mjs");
  const filename=path.resolve(output);
  try { await fs.lstat(filename); throw Error("输出文件已存在，请另选文件名。"); }
  catch(e) { if(e.code!=="ENOENT") throw e; }
  await fs.mkdir(path.dirname(filename),{recursive:true});
  const work=await fs.mkdtemp(path.join(path.dirname(filename),".weekly-ppt-"));
  const draft=path.join(work,"draft"), released=path.join(work,"verified");
  await Promise.all([draft,released].map(p=>fs.mkdir(p)));
  const font=brief.font || "PingFang SC";
  const fontPolicy={basis:"design",families:[font]};
  const showCover=pages[0].kind==="cover";
  const presentation=Presentation.create({slideSize:{width:1280,height:720}});
  const master=presentation.masters.add("技术周报");
  const nativeTables=[];
  for(const [i,p] of pages.entries()) {
    const layout=layouts[i];
    const masterLayout=presentation.layouts.add("周报 "+p.number);
    masterLayout.setParentLayoutId(master.id);
    const items=layout.boxes.map(({text,bg,...role})=>bg?null:defineLayoutSlot(masterLayout,{...role,bodySubtitle:false}));
    addPage({presentation,input:{layout,slots:{layoutId:masterLayout.id,fill:fillLayoutSlot,items},
      picture:images.get(p.topic?.topic),notes:makeSpeakerNotesParagraphs(p.noteInput)}});
    if(layout.tables.length)nativeTables.push(i+1);
  }
  const candidatePath=path.join(draft,"draft.pptx"), finalPath=path.join(released,"report.pptx");
  await (await PresentationFile.exportPptx(presentation)).save(candidatePath);
  const custom=!showCover ? {layoutArgs:["--cover-role","none"],
    coverOmissionRequestQuote:brief.noCoverRequest||brief.techOnly} : {};
  await finalizePresentation({
    workspaceDir:work,candidatePath,finalPath,pythonExecutable:python,
    requestedSlideCount:pages.length-Number(showCover),fontPolicy,
    integrityValidatorPath:tool("inspect_presentation_package_integrity.py"),
    layoutValidatorPath:tool("inspect_presentation_layout_geometry.py"),
    coverOmissionRequestQuote:custom.coverOmissionRequestQuote,
    layoutArgs:["--expected-slide-size-emu","12192000,6858000","--validate-bullet-geometry",...nativeTables.flatMap(i=>["--require-native-table-slide",String(i)]),...(custom.layoutArgs || [])],
    requiredNativeTableOwnerSlides:nativeTables,requiredNativeChartOwnerSlides:[],
    verifyArtifactToolImport:true,receiptPath:path.join(work,"checks.json"),
  });
  const saved=await PresentationFile.importPptx(await FileBlob.load(finalPath));
  if(saved.slides.items.length!==pages.length) throw Error("技术页数量不符。");
  for(const [i,slide] of saved.slides.items.entries()){
    const current=pages[i];
    if(current && ![...current.noteInput.cues,...current.noteInput.sources].every(x=>slide.speakerNotes.text.includes(x)))
      throw Error("第 "+(i+1)+" 页的讲者备注未完整保留。");
    const expected=layouts[i].tables;
    if(slide.tables.items.length!==expected.length)throw Error("回读表格数量不符");
    for(const [j,t] of expected.entries())for(const [r,row] of t.values.entries())for(const [c,v] of row.entries()){
      if(slide.tables.items[j].getCell(r,c).text.toString()!==v)
        throw Error("第 "+(i+1)+" 页表格回读与备稿不符");
    }
    const img=await saved.export({slide,format:"png",scale:1});
    await fs.writeFile(path.join(work,"slide-"+(i+1)+".png"),new Uint8Array(await img.arrayBuffer()));
  }
  await fs.copyFile(finalPath,filename,constants.COPYFILE_EXCL);
  console.log("已生成 "+filename+"\n请逐页检查预览 "+work);
}
main().catch(e=>{console.error(e.message);process.exitCode=1;});
