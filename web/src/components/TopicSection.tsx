import type { PaperView } from '../lib/view'
import { PaperCard } from './PaperCard'

export function TopicSection({ papers, date }: { papers: PaperView[]; date: string }) {
  return (
    <section id="papers" class="mt-[46px] max-[760px]:mt-9">
      <div class="flex flex-col gap-3.5">
        {papers.map((paper) => <PaperCard key={paper.id} paper={paper} date={date} />)}
      </div>
    </section>
  )
}
