// Browsing groups are derived from names; physical limits always use source values.
export const regions = [
 {id:'head',title:'头部与颈部',hint:'颈部、头部各轴'},
 {id:'base',title:'躯干与基座',hint:'自由基座与躯干关节'},
 {id:'left',title:'左腿',hint:'髋、膝、踝及被动关节'},
 {id:'right',title:'右腿',hint:'髋、膝、踝及被动关节'},
 {id:'other',title:'其他结构',hint:'保留原始关节名称'}
];
export function jointRegion(joint){
 const name=joint.name.toLowerCase();
 if(/head|neck/.test(name))return 'head';
 if(/(?:^|_)left(?:_|$)|(?:^|_)l(?:_|$)/.test(name))return 'left';
 if(/(?:^|_)right(?:_|$)|(?:^|_)r(?:_|$)/.test(name))return 'right';
 if(joint.type==='free'||/trunk|base|torso/.test(name))return 'base';
 return 'other';
}
export function jointLabel(joint){
 const name=joint.name.toLowerCase();
 const part=[['hip','髋'],['knee','膝'],['ankle','踝'],['neck','颈'],['head','头']].find(([key])=>name.includes(key));
 const axis=[['yaw','偏航'],['pitch','俯仰'],['roll','侧倾']].find(([key])=>name.includes(key));
 if(joint.type==='free')return '自由基座';
 return part?part[1]+(axis?' · '+axis[1]:''):joint.name;
}
export function jointKind(joint){
 if(joint.type==='free')return 'base';
 if(joint.actuation==='direct')return 'active';
 if(joint.actuation==='passive')return 'passive';
 return 'unknown';
}
