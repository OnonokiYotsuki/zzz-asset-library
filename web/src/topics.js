import { topicLabel } from './api'

// Chapter5、S2Chapter5 中间加空格
const pretty = (t) => t.replace(/^(S\d)?Chapter(?=\d)/, (_, s) => `${s ? s + ' ' : ''}Chapter `)
// 剧情代号按开头分组；C01、O00 自己带字母，不用再写组名
const family = (t) => (/^C\d/.test(t) ? 'C' : /^O(VA)?\d/.test(t) ? 'O' : /^(S\d)?Chapter\d/.test(t) ? pretty(t).replace(/ ?\d+$/, '') : '')

// 把 [小类, 数量] 排成几组子分类：[{ name, all, subs: [{ id, name, label, count }] }]，all 是整组一起看
export function sections(counts) {
  const heads = new Map()
  for (const [id, count] of counts) {
    const [head, ...rest] = id.split('/')
    const tail = rest.join('/')
    if (!heads.has(head)) heads.set(head, [])
    heads.get(head).push({ id, tail, count, name: pretty(tail || topicLabel(head)) })
  }
  const out = []
  const add = (name, subs, all) => {
    // 有编号的和英文名按字母、数字排，中文的后端已经排好
    if (subs.every((x) => /^[\w.]+$/.test(x.tail))) subs.sort((a, b) => a.tail.localeCompare(b.tail, 'en', { numeric: true }))
    const chapters = subs.every((x) => /^(S\d)?Chapter/.test(x.tail)) // 全是章节，只写数字
    out.push({ name, all, subs: subs.map((x) => ({ ...x, label: chapters ? x.tail.replace(/^(S\d)?Chapter/, '') : x.name })) })
  }
  const flat = [...heads.values()].filter((v) => v.length === 1 && !v[0].tail).flat()
  if (flat.length) add('', flat)
  for (const [head, list] of heads) {
    const subs = list.filter((x) => x.tail)
    if (!subs.length) continue
    if (heads.size > 1) {
      add(topicLabel(head), subs, subs.length > 1 ? { id: head, name: topicLabel(head) } : null)
      continue
    }
    const groups = {}
    for (const x of subs) (groups[family(x.tail)] ??= []).push(x)
    for (const [f, x] of Object.entries(groups).sort((a, b) => !a[0] - !b[0])) add(f.length > 1 ? f : '', x)
  }
  return out.reduce((n, s) => n + s.subs.length, 0) > 1 ? out : []
}
