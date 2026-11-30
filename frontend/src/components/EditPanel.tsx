import clsx from 'clsx'
import { Check, Download, FileText, Loader2, Sparkles, X } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { api, type DocumentPage, type EditTarget } from '../api'
import { diffWords } from '../lib/diff'

export interface EditState {
  target: EditTarget
  revisedSoFar: string
  streaming: boolean
  applied: boolean
  error?: string
}

interface Props {
  edit: EditState | null
  applying: boolean
  onApply: () => void
  onDiscard: () => void
}

export function EditPanel({ edit, applying, onApply, onDiscard }: Props) {
  const [pages, setPages] = useState<DocumentPage[]>([])
  const targetRef = useRef<HTMLDivElement>(null)
  const documentId = edit?.target.document_id

  useEffect(() => {
    if (!documentId) {
      setPages([])
      return
    }
    let cancelled = false
    api
      .getDocumentPages(documentId)
      .then((p) => !cancelled && setPages(p))
      .catch(() => !cancelled && setPages([]))
    return () => {
      cancelled = true
    }
  }, [documentId])

  useEffect(() => {
    targetRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }, [edit?.target.page, pages.length])

  const diff = useMemo(
    () => (edit && !edit.streaming ? diffWords(edit.target.original_text, edit.revisedSoFar) : null),
    [edit],
  )

  if (!edit) return null
  const { target, revisedSoFar, streaming, applied, error } = edit

  // While the page list hasn't loaded yet (or failed), still show the one page being edited.
  const displayPages = pages.length ? pages : [{ page: target.page, text: target.original_text }]

  return (
    <>
      <div className="fixed inset-0 z-30 bg-black/50 backdrop-blur-sm xl:hidden" onClick={onDiscard} />
      <aside className="fixed inset-y-0 right-0 z-40 flex w-full max-w-lg animate-fade-up flex-col border-l border-white/5 bg-ink-900 xl:static xl:z-auto">
        <header className="flex items-start gap-3 border-b border-white/5 px-5 py-4">
          <span className="brand-gradient grid size-8 shrink-0 place-items-center rounded-lg text-white">
            <Sparkles className="size-4" />
          </span>
          <div className="min-w-0 flex-1">
            <p className="flex items-center gap-1.5 truncate text-sm font-semibold text-white">
              <FileText className="size-4 shrink-0 text-zinc-500" />
              <span className="truncate">{target.filename}</span>
            </p>
            <p className="mt-0.5 text-xs text-zinc-500">
              {streaming ? 'Writing the edit…' : applied ? 'Applied to the document' : 'Review the change'} · page{' '}
              {target.page}
            </p>
          </div>
          <button onClick={onDiscard} className="rounded-lg p-1.5 text-zinc-400 hover:bg-white/5" aria-label="Close">
            <X className="size-5" />
          </button>
        </header>

        <div className="flex-1 overflow-y-auto px-5 py-5">
          {displayPages.map((p) => {
            const isTarget = p.page === target.page
            return (
              <div key={p.page} ref={isTarget ? targetRef : undefined} className="mb-6 last:mb-0">
                <p
                  className={clsx(
                    'mb-2 flex items-center gap-2 text-[11px] font-semibold tracking-wider uppercase',
                    isTarget ? 'text-clay' : 'text-zinc-500',
                  )}
                >
                  {isTarget && streaming && <Loader2 className="size-3 animate-spin" />}
                  Page {p.page}
                  {isTarget && <span className="normal-case text-zinc-500">· being edited</span>}
                </p>

                {!isTarget && (
                  <p className="rounded-xl bg-ink-800/30 px-4 py-3 text-[13px] leading-6 whitespace-pre-wrap text-zinc-500">
                    {p.text}
                  </p>
                )}

                {isTarget && streaming && (
                  <div className="rounded-xl border-l-2 border-clay bg-ink-800/60 px-4 py-3 text-[14px] leading-7 whitespace-pre-wrap text-zinc-100">
                    {revisedSoFar}
                    <span className="ml-0.5 inline-block h-4 w-2 animate-blink bg-clay align-middle" />
                  </div>
                )}

                {isTarget && !streaming && (
                  <div className="rounded-xl border-l-2 border-clay bg-ink-800/60 px-4 py-3 text-[14px] leading-7 whitespace-pre-wrap text-zinc-100">
                    {diff?.map((op, i) => {
                      if (op.type === 'equal') return <span key={i}>{op.text}</span>
                      if (op.type === 'insert')
                        return (
                          <mark key={i} className="rounded bg-emerald-500/20 text-emerald-200">
                            {op.text}
                          </mark>
                        )
                      return (
                        <span key={i} className="text-red-400/70 line-through">
                          {op.text}
                        </span>
                      )
                    })}
                  </div>
                )}
              </div>
            )
          })}

          {error && (
            <div className="mt-4 rounded-xl bg-red-500/10 px-3 py-2.5 text-sm text-red-300 ring-1 ring-red-500/20">
              {error}
            </div>
          )}
        </div>

        {!streaming && !error && (
          <footer className="flex gap-2 border-t border-white/5 px-5 py-4">
            {applied ? (
              <button
                onClick={() => api.downloadDocument(target.document_id)}
                className="brand-gradient flex flex-1 items-center justify-center gap-1.5 rounded-xl px-4 py-2.5 text-sm font-semibold text-white shadow-lg shadow-clay/20 transition hover:brightness-110"
              >
                <Download className="size-4" />
                Download edited file
              </button>
            ) : (
              <>
                <button
                  onClick={onDiscard}
                  className="flex-1 rounded-xl px-4 py-2.5 text-sm font-semibold text-zinc-300 ring-1 ring-white/10 transition hover:bg-white/5"
                >
                  Discard
                </button>
                <button
                  onClick={onApply}
                  disabled={applying}
                  className="brand-gradient flex flex-1 items-center justify-center gap-1.5 rounded-xl px-4 py-2.5 text-sm font-semibold text-white shadow-lg shadow-clay/20 transition hover:brightness-110 disabled:opacity-60"
                >
                  {applying ? <Loader2 className="size-4 animate-spin" /> : <Check className="size-4" />}
                  Apply to document
                </button>
              </>
            )}
          </footer>
        )}
      </aside>
    </>
  )
}
