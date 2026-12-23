import type { PaperView } from '../lib/view'
import type { TopicSummary } from '../lib/types'
import { PaperCard } from './PaperCard'

export const topicAnchor = (id: string) => `topic-${encodeURIComponent(id)}`

export function TopicSection({ papers, topics, date }: { papers: PaperView[]; topics: TopicSummary[]; date: string }) {
  return (
    <div>
      {topics.map((topic) => {
        const group = papers.filter((paper) => paper.topicIds.includes(topic.id))
        if (!group.length) return null
        return (
          <section key={topic.id} id={topicAnchor(topic.id)} class="mt-[46px] scroll-mt-[55px] min-[1260px]:scroll-mt-0 max-[760px]:mt-9">
            <div class="mb-3.5 flex items-baseline gap-3">
              <h2 class="m-0 text-xl font-semibold">{topic.name}</h2>
              <span class="ml-auto text-sm tabular-nums text-faint">{group.length} 篇</span>
            </div>
            <div class="flex flex-col gap-3.5">
              {group.map((paper) => <PaperCard key={paper.id} paper={paper} date={date} />)}
            </div>
          </section>
        )
      })}
      {!papers.length && <p class="mt-8 text-muted-foreground">没有匹配的论文</p>}
    </div>
  )
}
