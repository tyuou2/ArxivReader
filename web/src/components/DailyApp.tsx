// 每日页：从 /api/daily/<日期> 取数据，按分类列出；右边是目录
import { useEffect, useMemo, useRef, useState } from 'preact/hooks'
import { fetchDaily, fetchDates, NotFound } from '../lib/api'
import { dateFromPath, weekdayOf } from '../lib/dates'
import { loadMath } from '../lib/math'
import { matchCount, query } from '../lib/store'
import { buildTopicDaily, matches, searchTerms, type PaperView } from '../lib/view'
import type { TopicSummary } from '../lib/types'
import { Calendar } from './Calendar'
import { Icon } from './Icon'
import { Popover } from './Popover'
import { Shell } from './Shell'
import { TopicSection } from './TopicSection'

type Load = { state: 'loading' } | { state: 'missing' } | { state: 'error'; message: string } | { state: 'ok'; papers: PaperView[]; topics: TopicSummary[] }

function NavButton({ to, icon, label }: { to: string | null; icon: 'left' | 'right'; label: string }) {
  const cls = 'inline-grid size-[34px] place-items-center rounded-lg border border-border bg-card'
  if (!to)
    return (
      <span class={`${cls} opacity-35`} aria-hidden="true">
        <Icon name={icon} />
      </span>
    )
  return (
    <a class={`${cls} hover:bg-secondary`} href={`/daily/${to}`} aria-label={label} title={to}>
      <Icon name={icon} />
    </a>
  )
}

export function DailyApp() {
  // 日期在地址里；构建时没有地址，所以挂上以后再读
  const [date, setDate] = useState<string | null>(null)
  const [load, setLoad] = useState<Load>({ state: 'loading' })
  const [dates, setDates] = useState<string[]>([])
  const [selectedTopic, setSelectedTopic] = useState('all')
  const [calOpen, setCalOpen] = useState(false)
  const dateBtn = useRef<HTMLButtonElement>(null)

  useEffect(() => setDate(dateFromPath(window.location.pathname) ?? ''), [])

  useEffect(() => {
    if (date === null) return
    if (date) document.title = `${date} · arXiv Reader`
    if (!date) return setLoad({ state: 'missing' })
    // KaTeX 和数据一起取，卡片出来时公式已经排好，版面不会再变（目录的落点靠它）；KaTeX 加载失败就显示公式原文
    Promise.all([fetchDaily(date), loadMath().catch(() => {})]).then(
      ([file]) => setLoad({ state: 'ok', ...buildTopicDaily(file) }),
      (err) => setLoad(err instanceof NotFound ? { state: 'missing' } : { state: 'error', message: String(err.message ?? err) })
    )
    fetchDates().then(setDates, () => setDates([]))
  }, [date])

  // 数据出来以后，带着 #papers 打开的要跳过去
  useEffect(() => {
    if (load.state !== 'ok' || !window.location.hash) return
    document.getElementById(decodeURIComponent(window.location.hash.slice(1)))?.scrollIntoView()
  }, [load.state])

  const terms = searchTerms(query.value)

  const shown = useMemo(() => {
    if (load.state !== 'ok') return []
    return load.papers.filter((p) => (selectedTopic === 'all' || p.topicIds.includes(selectedTopic)) && (!terms.length || matches(p, terms)))
  }, [load, query.value, selectedTopic])

  const inScope = shown.length
  useEffect(() => {
    matchCount.value = inScope
  }, [inScope])

  const day = date ?? ''
  const i = dates.indexOf(day)
  const prev = i >= 0 && i < dates.length - 1 ? dates[i + 1] : null
  const next = i > 0 ? dates[i - 1] : null

  return (
    <Shell daily>
      <div class="relative">
        <div class="mt-[18px] flex items-center gap-2">
          <h1 class="m-0 min-w-0 flex-1 text-base font-normal">
            <button
              ref={dateBtn}
              type="button"
              aria-label="选日期"
              onClick={() => setCalOpen(!calOpen)}
              class="group inline-flex items-baseline gap-2.5 whitespace-nowrap text-3xl max-[760px]:text-2xl"
            >
              {day}
              <span class="text-lg text-faint max-[760px]:text-base">{day && weekdayOf(day)}</span>
              <Icon name="down" class={`size-[18px] self-center text-faint transition-transform group-hover:text-foreground ${calOpen ? 'rotate-180' : ''}`} />
            </button>
          </h1>
          <NavButton to={prev} icon="left" label="前一天" />
          <NavButton to={next} icon="right" label="后一天" />
        </div>
        <Popover anchor={dateBtn} open={calOpen} onClose={() => setCalOpen(false)} align="left" label="日历">
          <Calendar dates={dates} current={day} />
        </Popover>

        {load.state === 'ok' && (
          <>
            <div class="mt-3 flex flex-wrap gap-x-[18px] gap-y-1.5 text-sm text-faint">
              <span>匹配论文 <b class="font-semibold tabular-nums text-foreground">{load.papers.length}</b></span>
              <span>当前显示 <b class="font-semibold tabular-nums text-foreground">{shown.length}</b></span>
            </div>
            <hr class="mt-[22px] w-[34%] border-0 border-t border-border" />
            <div class="mt-6 flex flex-wrap gap-2" aria-label="研究主题">
              {[{ id: 'all', name: '全部主题', count: load.papers.length }, ...load.topics].map((topic) => (
                <button key={topic.id} type="button" onClick={() => setSelectedTopic(topic.id)} aria-pressed={selectedTopic === topic.id}
                  class={`rounded-lg border px-3 py-1.5 text-sm transition-colors ${selectedTopic === topic.id ? 'border-foreground bg-foreground text-background' : 'border-border bg-card text-muted-foreground hover:bg-secondary'}`}>
                  {topic.name}<span class="ml-2 tabular-nums opacity-70">{topic.count}</span>
                </button>
              ))}
            </div>
            <TopicSection papers={shown} date={day} />
            {shown.length === 0 && <p class="mt-8 text-muted-foreground">没有匹配的论文</p>}
          </>
        )}
        {load.state === 'missing' && <p class="mt-10 text-muted-foreground">没有 {day || '这一天'} 的数据</p>}
        {load.state === 'error' && <p class="mt-10 text-muted-foreground">加载失败：{load.message}</p>}
      </div>
    </Shell>
  )
}
