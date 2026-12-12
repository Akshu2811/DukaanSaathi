import type { ReactNode } from 'react'
import { BrandMark } from '../../components/BrandMark.tsx'
import { Storefront } from '../../components/Decor.tsx'
import { useI18n } from '../../i18n/useI18n.ts'
import { AuthBackdrop } from './AuthBackdrop.tsx'

/** The three brand lines; the last one is the saffron one. */
function Headline({ className }: { className: string }) {
  const { t } = useI18n()
  return (
    <p className={className}>
      <span className="block">{t.brandLine1}</span>
      <span className="block">{t.brandLine2}</span>
      <span className="block text-accent">{t.brandLine3}</span>
    </p>
  )
}

/**
 * The frame shared by sign-in and sign-up. Desktop: the indigo brand panel with the kirana
 * storefront beside the form. Phone: the same words, short, above the form. All artwork is
 * decorative and sits behind the content.
 */
export function AuthLayout({ children }: { children: ReactNode }) {
  const { t } = useI18n()
  return (
    <div className="grid min-h-dvh lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
      <aside className="relative hidden flex-col overflow-hidden bg-panel p-10 text-on-panel xl:p-14 lg:flex">
        <div className="relative flex items-center gap-3">
          <BrandMark className="size-10 ring-1 ring-panel-line" />
          <span className="text-xl font-bold tracking-tight">DukaanSaathi</span>
        </div>
        <div className="relative mt-14 max-w-md xl:mt-16">
          <p className="text-xs font-semibold tracking-[0.2em] text-accent uppercase">{t.brandEyebrow}</p>
          <Headline className="mt-4 text-[2.75rem] leading-[1.12] font-bold tracking-tight xl:text-5xl xl:leading-[1.12]" />
          <p className="mt-5 max-w-xs text-lg leading-relaxed text-on-panel-muted">{t.brandText}</p>
        </div>
        <Storefront className="relative mt-auto w-full max-w-lg pt-8" />
        <p className="relative mt-6 text-sm text-on-panel-muted">English · हिन्दी · తెలుగు · ಕನ್ನಡ</p>
      </aside>

      <div className="relative flex flex-col justify-start overflow-hidden px-5 pt-20 pb-10 sm:px-10 lg:justify-center lg:py-16">
        <span aria-hidden data-decor="flow-bg" className="flow-bg" />
        <AuthBackdrop />
        <div className="relative mx-auto w-full max-w-sm">
          <div className="mb-7 lg:hidden">
            <div className="flex items-center gap-3">
              <BrandMark className="size-10" />
              <span className="text-lg font-bold tracking-tight">DukaanSaathi</span>
            </div>
            {/* The storefront sits on an indigo band, as on desktop, small enough to keep the form in reach. */}
            <div className="relative mt-5 flex items-end justify-between gap-3 overflow-hidden rounded-2xl bg-panel p-4 text-on-panel">
              <div className="relative min-w-0">
                <Headline className="text-xl leading-tight font-bold tracking-tight" />
                <p className="mt-1.5 text-xs text-on-panel-muted">{t.brandText}</p>
              </div>
              <Storefront className="relative w-32 shrink-0" />
            </div>
          </div>

          {children}
        </div>
      </div>
    </div>
  )
}
