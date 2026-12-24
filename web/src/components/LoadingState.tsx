import type { ComponentChildren } from 'preact'
import css from './LoadingState.module.css'

function Bar({ class: cls = '' }: { class?: string }) {
  return <span aria-hidden="true" class={`${css.bar} rounded-md ${cls}`} />
}

export function LoadingState({ label, children }: { label: string; children: ComponentChildren }) {
  return (
    <div aria-busy="true" aria-live="polite" class="relative">
      <div role="status" class="mb-5 flex items-center gap-2.5 text-sm text-muted-foreground">
        <span aria-hidden="true" class={css.spinner} />
        <span>{label}<span aria-hidden="true" class={css.dots}><i /><i /><i /></span></span>
      </div>
      {children}
    </div>
  )
}

export function HomeLoading() {
  return (
    <LoadingState label="正在加载首页">
      <section class="mt-11 grid grid-cols-[150px_minmax(0,1fr)] gap-x-7 first:mt-[18px] max-[760px]:mt-8 max-[760px]:grid-cols-1">
        <h2 class="m-0 pt-2.5 text-xl font-semibold max-[760px]:pb-3 max-[760px]:pt-0">最新</h2>
        <div class="rounded-xl border border-border bg-card px-[22px] py-[18px]">
          <div class="flex items-center justify-between"><Bar class="h-6 w-36" /><Bar class="h-[34px] w-16 rounded-lg" /></div>
          <div class="mt-5 space-y-3"><Bar class="h-4 w-full" /><Bar class="h-4 w-4/5" /><Bar class="h-4 w-3/4" /></div>
        </div>
      </section>
      <section class="mt-11 grid grid-cols-[150px_minmax(0,1fr)] gap-x-7 max-[760px]:mt-8 max-[760px]:grid-cols-1">
        <h2 class="m-0 pt-2.5 text-xl font-semibold max-[760px]:pb-3 max-[760px]:pt-0">统计</h2>
        <div class="grid grid-cols-4 gap-3.5 max-[760px]:grid-cols-2">
          {Array.from({ length: 4 }, (_, i) => <div key={i} class="h-[112px] rounded-xl border border-border bg-card p-5"><Bar class="mx-auto h-4 w-4" /><Bar class="mx-auto mt-3 h-7 w-16" /><Bar class="mx-auto mt-2 h-4 w-14" /></div>)}
        </div>
      </section>
      <section class="mt-11 grid grid-cols-[150px_minmax(0,1fr)] gap-x-7 max-[760px]:mt-8 max-[760px]:grid-cols-1">
        <h2 class="m-0 pt-2.5 text-xl font-semibold max-[760px]:pb-3 max-[760px]:pt-0">归档</h2>
        <div class="rounded-xl border border-border bg-card px-[22px] py-4">
          <Bar class="mb-4 h-5 w-24" />
          {Array.from({ length: 5 }, (_, i) => <div key={i} class="flex h-10 items-center gap-3 border-t border-border"><Bar class="h-4 w-24" /><Bar class="h-4 w-10" /><Bar class="h-4 flex-1" /></div>)}
        </div>
      </section>
    </LoadingState>
  )
}

export function DailyLoading() {
  return (
    <LoadingState label="加载ing">
      <div class="mt-3 flex gap-5"><Bar class="h-4 w-28" /><Bar class="h-4 w-24" /></div>
      <Bar class="mt-6 h-px w-1/3" />
      <div class="mt-8 space-y-3">
        {Array.from({ length: 3 }, (_, i) => (
          <section key={i} class="rounded-xl border border-border bg-card p-6">
            <div class="mb-5 flex items-center justify-between"><Bar class="h-6 w-32" /><Bar class="h-4 w-12" /></div>
            <div class="space-y-3"><Bar class="h-6 w-4/5" /><Bar class="h-4 w-2/5" /><Bar class="h-4 w-full" /><Bar class="h-4 w-11/12" /><Bar class="h-4 w-3/4" /></div>
          </section>
        ))}
      </div>
    </LoadingState>
  )
}
