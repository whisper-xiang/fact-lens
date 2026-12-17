export const PHASES = ['规划问题', '检索证据', '分章撰写', '全文审读', '事实审稿', '研究附录']

export function phaseOf(text: string) {
  if (/研究附录/.test(text)) return 5
  if (/读者审稿/.test(text)) return 3
  if (/审稿|引文与数据/.test(text)) return 4
  if (/统稿/.test(text)) return 3
  if (/写前|补检|补写|研读|撰写|原子事实/.test(text)) return 2
  if (/本地资料库|专题目录|追查原文|检索|收录|对照|追踪|缺口/.test(text)) return 1
  return 0
}

export function elapsed(iso: string) {
  const s = Math.max(0, Math.floor((Date.now() - new Date(iso).getTime()) / 1000))
  const m = Math.floor(s / 60)
  const h = Math.floor(m / 60)
  if (h) return h + ' 小时 ' + (m % 60) + ' 分'
  if (m) return m + ' 分 ' + String(s % 60).padStart(2, '0') + ' 秒'
  return s + ' 秒'
}
