// UI convenience targets; registered task ranges remain authoritative.
const directions = [
 ['forward', '前进', 'lin_vel_x', 1], ['backward', '后退', 'lin_vel_x', -1],
 ['left', '左移', 'lin_vel_y', 1], ['right', '右移', 'lin_vel_y', -1],
 ['turn-left', '左转', 'ang_vel_z', 1], ['turn-right', '右转', 'ang_vel_z', -1]
];
export function presetAxes(command) {
 if (!command.supported || command.kind !== 'velocity' || !command.fields.every(f => f.range[0] <= 0 && f.range[1] >= 0)) return [];
 return ['lin_vel_x', 'lin_vel_y', 'ang_vel_z'].flatMap(key => {
  const index = command.fields.findIndex(f => f.key === key);
  if (index < 0) return [];
  const field = command.fields[index], max = Math.max(Math.abs(field.range[0]), Math.abs(field.range[1]));
  return max > 0 ? [{index, key, label: key === 'ang_vel_z' ? '转弯速度' : key === 'lin_vel_y' ? '横移速度' : '前后速度', unit: field.unit, max, value: Math.min(.5, max)}] : [];
 });
}
export function commandPresets(command, speeds = {}) {
 if (!command.supported) return [];
 if (command.kind === 'posture' && command.fields.length === 1 && command.fields[0].choices) {
  return command.fields[0].choices.map(choice => ({id: 'choice-' + choice.value, label: choice.label, values: [choice.value], enabled: true}));
 }
 const axes = presetAxes(command);
 return directions.flatMap(([id, label, key, sign]) => {
  const axis = axes.find(a => a.key === key);
  if (!axis) return [];
  const range = command.fields[axis.index].range;
  if (sign > 0 ? range[1] <= 0 : range[0] >= 0) return [];
  const speed = speeds[key] ?? axis.value, valid = Number.isFinite(speed) && speed > 0 && speed <= axis.max;
  const values = command.fields.map(() => 0);
  values[axis.index] = sign * Math.min(speed, sign > 0 ? range[1] : -range[0]);
  return [{id, label, values, enabled: valid}];
 });
}
