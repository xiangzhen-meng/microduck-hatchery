import fs from 'node:fs/promises';
import { Presentation, PresentationFile } from '@oai/artifact-tool';
import { pathToFileURL } from 'node:url';
import path from 'node:path';

const root = '/Users/mengxz/Developer/microduck-hatchery';
const skillDir = '/Users/mengxz/.codex/plugins/cache/openai-primary-runtime/presentations/26.1105.12137/skills/presentations';
const finalPath = path.join(root, 'output/presentation/Microduck-Implementation-Plan.pptx');
const draftPath = path.join(root, '.build/presentation/draft.pptx');
const outDir = path.join(root, '.build/presentation/rendered');
await fs.mkdir(outDir, { recursive: true });

const { resolvePresentationFont, finalizePresentation } = await import(pathToFileURL(path.join(skillDir, 'container_tools/artifact_tool_utils.mjs')).href);
const font = resolvePresentationFont({ fontFamily: 'Arial' });
const ppt = Presentation.create({ slideSize: { width: 1280, height: 720 } });
const C = { navy: '#12283F', ink: '#1D2B38', teal: '#1D8A83', mint: '#D9EFEB', bg: '#F5F7F6', white: '#FFFFFF', gray: '#5C6C78', line: '#D6DFE2', amber: '#E7A844', pale: '#EAF1F3' };

function shape(slide, geom, x, y, w, h, fill='none', line='none', name='') {
  return slide.shapes.add({ geometry: geom, name, position: { left:x, top:y, width:w, height:h }, fill, line: { style:'solid', fill:line, width: line==='none' ? 0 : 1 } });
}
function txt(slide, text, x, y, w, h, size, color=C.ink, bold=false, opts={}) {
  const s = shape(slide, 'textbox', x,y,w,h,'none','none',opts.name||'');
  s.text = text;
  s.text.style = { typeface: font, fontSize:size, color, bold, alignment: opts.align||'left', verticalAlignment: opts.valign||'middle', wrap:'square', ...opts.style };
  return s;
}
function base(title, n, eyebrow='MICRODUCK HATCHERY') {
  const s = ppt.slides.add(); s.background.fill = C.bg;
  txt(s, eyebrow, 64, 30, 600, 22, 13, C.teal, true);
  txt(s, title, 64, 64, 1120, 58, 34, C.navy, true);
  shape(s,'rect',64,132,1152,2,C.line);
  txt(s, String(n).padStart(2,'0'), 1170, 674, 50, 20, 12, C.gray, false, {align:'right'});
  return s;
}
function notes(s, body='') {
  s.speakerNotes.text = `来源：Microduck_Hatchery_快速实机与高级开发规划_2026-12-23.pdf；不吃鸭力_Microduck机械设计基础大作业_实践指导手册.pdf。${body ? '\n'+body : ''}`;
}
function bulletList(slide, items, x,y,w, lineH=44, size=20, color=C.ink) {
  items.forEach((t,i)=>{
    shape(slide,'ellipse',x,y+i*lineH+12,9,9,C.teal);
    txt(slide,t,x+22,y+i*lineH,w-22,lineH-2,size,color,false,{valign:'top'});
  });
}

// 1. Cover
{
 const s=ppt.slides.add(); s.background.fill=C.navy;
 shape(s,'rect',0,0,16,720,C.teal);
 txt(s,'MICRODUCK HATCHERY',72,86,650,28,16,'#8FE0D5',true);
 txt(s,'实施计划',72,164,800,82,56,C.white,true);
 txt(s,'从硬件基线到可复现演示',76,254,760,48,27,'#D8E5EA',false);
 shape(s,'rect',76,342,110,5,C.teal);
 txt(s,'2026.11.10 — 2026.12.23',76,380,560,34,21,C.white,true);
 txt(s,'实机集成  ·  机械与动力学  ·  动作设计  ·  强化学习',76,435,900,34,18,'#C4D3DB');
 // restrained editable motif: signal path and milestone dots
 shape(s,'rect',940,0,340,720,'#18344C');
 const ys=[170,270,370,470,570];
 shape(s,'rect',1017,164,3,414,'#2F666D');
 ys.forEach((yy,i)=>{shape(s,'ellipse',1004,yy,28,28,i===4?C.amber:C.teal);txt(s,String(i+1),1004,yy,28,28,13,C.white,true,{align:'center'});});
 ['盘点','联调','基线','部署','冻结'].forEach((v,i)=>txt(s,v,1052,ys[i]-2,160,32,18,C.white,i===4));
 txt(s,'12/23',1078,614,120,28,15,'#8FE0D5',true);
 notes(s);
}

// 2. Execution principles
{
 const s=base('执行节奏与依赖关系',2);
 txt(s,'四条工作线并行，实机按门槛逐级开放',64,158,1000,34,23,C.ink,true);
 const lanes=[
  ['实机关键路径','供电与总线 → 关节映射 → 安全校准 → 低风险动作',C.teal],
  ['结构与动力学','实测几何/质量 → 机构建模 → 支撑与负载分析 → 实机误差', '#3976A8'],
  ['动作设计','关键帧 → 平滑轨迹 → 仿真检查 → 保护条件下实测', '#7B6AAE'],
  ['强化学习','代码/接口核对 → PPO 基线 → 候选评估 → 受控部署', '#C38A30'],
 ];
 lanes.forEach((d,i)=>{
   const y=222+i*94;
   shape(s,'rect',64,y,230,66,d[2]);
   txt(s,d[0],82,y,200,66,20,C.white,true);
   shape(s,'rect',294,y,922,66,C.white,C.line);
   txt(s,d[1],322,y,862,66,20,C.ink,false);
 });
 shape(s,'rect',64,610,1152,42,C.mint);
 txt(s,'安全原则：策略先离线对齐，再板端只读推理，最后才考虑低幅度实机动作。',82,610,1116,42,18,C.navy,true);
 notes(s,'排期基于项目规划文件的关键路径与实践手册的分级试验原则。');
}

// 3. Week 1-2
{
 const s=base('阶段一｜建立基线与打通联调',3,'11/10 — 11/23');
 txt(s,'前两周的重点是确认真实硬件与软件接口，形成可追溯的基准。',64,158,1120,36,21,C.gray);
 const x1=64,x2=652,w=564;
 txt(s,'11/10–11/16  盘点与冻结',x1,214,w,38,22,C.teal,true);
 bulletList(s,['确认舵机型号、总线协议、电源树、HAT 引脚与 CAD 版本','完成单舵机台架和 Radxa 通信验证','测量关节、连杆、质量、足底；统一坐标系与零位','冻结模型版本，核对关节顺序、观测/动作接口和频率'],x1,266,w,54,18);
 txt(s,'阶段产物',x1,500,w,28,17,C.gray,true);
 txt(s,'硬件/缺件清单 · 关节映射初稿 · 模型接口表',x1,530,w,46,18,C.navy,true);
 shape(s,'rect',624,214,1,370,C.line);
 txt(s,'11/17–11/23  分组联调',x2,214,w,38,22,C.teal,true);
 bulletList(s,['按组接入舵机，扫描 ID 并读取位置与状态','接入 IMU，初核方向、零位和软限位','绘制整机运动链与单腿 2R 简图','建立舞蹈关键帧工具；跑通仿真 reset/step 与 PPO smoke test'],x2,266,w,54,18);
 txt(s,'阶段产物',x2,500,w,28,17,C.gray,true);
 txt(s,'机构图初稿 · 运动学脚本 · 仿真基线 · 联调记录',x2,530,w,46,18,C.navy,true);
 notes(s);
}

// 4. Week 3-4
{
 const s=base('阶段二｜形成可控原型与运动学基线',4,'11/24 — 12/07');
 const s1=base; // visual structure for two milestones
 const weeks=[
  {date:'11/24–11/30',title:'15 关节可控原型',color:C.teal,items:['逐关节回读与低幅度控制','验证停止流程、温升、压降、掉线与机械干涉','首版校准表与质量/质心估计','低风险动作完成仿真限位与姿态检查'],out:'原型记录 · 校准/限位表 · 安全日志 · 一套完整仿真动作'},
  {date:'12/01–12/07',title:'理论分析与动作 V1',color:'#3976A8',items:['保护条件下回归基础姿态与关节序列','完成正逆运动学、雅可比、奇异位形分析','估算关键姿态转矩；分析承力件静载风险','关键帧、平滑过渡、节拍与安全限幅'],out:'推导与轨迹图 · 结构风险清单 · 舞蹈 V1 · 候选策略评估'},
 ];
 weeks.forEach((wk,i)=>{
  const x=64+i*588;
  shape(s,'rect',x,178,556,68,wk.color);
  txt(s,wk.date,x+18,183,190,27,16,C.white,true);
  txt(s,wk.title,x+18,208,520,32,23,C.white,true);
  bulletList(s,wk.items,x+8,274,540,52,18);
  shape(s,'rect',x,510,556,100,C.pale);
  txt(s,'交付',x+18,520,80,22,15,C.gray,true);
  txt(s,wk.out,x+18,548,520,50,17,C.navy,true,{valign:'top'});
 });
 notes(s);
}

// 5. Week 5-6
{
 const s=base('阶段三｜对齐仿真、实机与候选策略',5,'12/08 — 12/19');
 const milestones=[
  {x:64,date:'12/08–12/14',title:'参数修正与动力学对照',items:['根据日志修正零位、限位和动作参数','分析质心、支撑域、足端接触与关节速度/加速度','闪身步扩展；踢球先做仿真或无球空气踢','Radxa 只读推理并记录延迟']},
  {x:652,date:'12/15–12/19',title:'分级部署与重复性验证',items:['离线输出对齐 → 板端推理 → 保护下低幅度测试','核验急停、超时与异常姿态停止','仿真比较 2–3 套动作并记录成功率、误差、姿态与滑移','安全门槛全部通过后才做受控 RL 实机验证']},
 ];
 milestones.forEach((m)=>{
  txt(s,m.date,m.x,180,540,24,16,C.teal,true);
  txt(s,m.title,m.x,211,540,38,23,C.navy,true);
  shape(s,'rect',m.x,258,540,2,C.teal);
  bulletList(s,m.items,m.x,284,540,62,19);
 });
 shape(s,'rect',64,574,1152,72,C.navy);
 txt(s,'若安全门槛未通过',86,584,260,24,16,'#8FE0D5',true);
 txt(s,'保留仿真结果、训练评估与明确的阻塞原因，不强行上机。',86,608,1088,30,20,C.white,true);
 notes(s);
}

// 6. Freeze and handoff
{
 const s=base('收尾阶段｜冻结、回归与展示',6,'12/20 — 12/23');
 const milestones=[['12/20','功能冻结','停止加入高风险新动作；确认供电、急停和复演流程'],['12/21–22','回归检查','重复运行动作；核对记录、版本、视频与实验数据'],['12/23','最终展示','演示实体原型与动作；提交分析、代码和归档资料']];
 shape(s,'rect',126,258,1010,4,C.line);
 milestones.forEach((m,i)=>{
  const x=120+i*390;
  shape(s,'ellipse',x,243,32,32,i===2?C.amber:C.teal);
  txt(s,m[0],x-40,294,260,28,18,C.teal,true);
  txt(s,m[1],x-40,332,280,36,25,C.navy,true);
  txt(s,m[2],x-40,382,290,100,18,C.ink,false,{valign:'top'});
 });
 txt(s,'归档包',64,526,200,32,19,C.gray,true);
 txt(s,'BOM · CAD/STEP 版本 · 接线与协议 · 关节映射/校准 · 动作轨迹与视频 · 实验 CSV · 训练配置、日志与 checkpoint · 部署说明',64,566,1120,72,18,C.navy,true,{valign:'top'});
 notes(s);
}

// 7. Acceptance
{
 const s=base('验收门槛与保底成果',7);
 const gates=[
  ['G1 上电安全','电源路径、极性、逻辑电平、急停确认；先空载后分组上电'],
  ['G2 单关节','单舵机可识别、回读、低幅度动作；确认 ID 与反馈'],
  ['G3 映射冻结','物理 ID、策略索引、方向、零位、限位和单位统一记录'],
  ['G4 组合控制','保护条件下组合动作可运行；停止、掉线和断电流程有效'],
 ];
 gates.forEach((g,i)=>{
  const y=166+i*82;
  txt(s,g[0],72,y,220,42,20,C.teal,true);
  shape(s,'rect',292,y+4,1,42,C.line);
  txt(s,g[1],320,y,850,48,18,C.ink);
 });
 shape(s,'rect',64,518,1152,128,C.mint);
 txt(s,'12 月 23 日保底成果',88,532,460,30,19,C.navy,true);
 txt(s,'可控实体原型与安全标定记录  ·  机构图和运动学推导  ·  基础仿真与至少一套完整仿真舞蹈  ·  过程日志与版本归档',88,570,1080,60,20,C.navy,false,{valign:'top'});
 notes(s,'验收门槛来自快速实机规划 G1-G4 与实践指导手册的保底成果范围。');
}

// Render editable deck previews and export draft.
for (let i=0;i<ppt.slides.items.length;i++) {
 const blob=await ppt.export({slide:ppt.slides.items[i],format:'png',scale:1});
 await fs.writeFile(path.join(outDir,`slide-${String(i+1).padStart(2,'0')}.png`),new Uint8Array(await blob.arrayBuffer()));
}
await (await PresentationFile.exportPptx(ppt)).save(draftPath);

const result=await finalizePresentation({
 workspaceDir:root,
 candidatePath:draftPath,
 finalPath,
 pythonExecutable:'/Users/mengxz/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3.12',
 integrityValidatorPath:path.join(skillDir,'container_tools/inspect_presentation_package_integrity.py'),
 layoutValidatorPath:path.join(skillDir,'container_tools/inspect_presentation_layout_geometry.py'),
 layoutArgs:['--expected-slide-size-emu','12192000,6858000','--validate-heading-fit'],
 requiredNativeTableOwnerSlides:[],
 requirements:{explicitTotalSlideCount:7},
 fontPolicy:{basis:'design',families:[font],scriptFonts:{ea:'Arial Unicode MS'}},
 verifyArtifactToolImport:true,
 receiptPath:path.join(root,'.build/presentation/validation.json'),
});
console.log(JSON.stringify({font,finalPath,result},null,2));
