import { useState } from 'react'
import { useApp } from '../context/AppContext.jsx'
import { buildReport, formatPct, bandLabel } from '../lib/report.js'
import { getStudyPlan } from '../api.js'

// Band to Tailwind token (existing tokens only).
const BAND_TEXT = {
  strong: 'text-pass',
  developing: 'text-xp',
  weak: 'text-fail',
  untested: 'text-texts',
}
const BAND_BAR = {
  strong: 'bg-pass',
  developing: 'bg-xp',
  weak: 'bg-fail',
  untested: 'bg-bg',
}

// A student-facing study report built entirely from the durable progress
// state (no network call), plus an optional LLM study-plan paragraph the
// learner can request on demand.
export default function ReportPanel() {
  const { state } = useApp()
  const report = buildReport(state)

  const [plan, setPlan] = useState('')
  const [planStatus, setPlanStatus] = useState('idle') // idle | loading | error
  const [planError, setPlanError] = useState('')

  if (!report) {
    return (
      <div className="h-full flex items-center justify-center text-texts text-sm">
        Open a source to see your report.
      </div>
    )
  }

  const runPlan = async () => {
    setPlanStatus('loading')
    setPlanError('')
    try {
      const facts = {
        book_title: report.bookTitle,
        grasp: report.grasp,
        level: report.level,
        xp: report.xp,
        chapters_tested: report.coverage.chaptersTested,
        total_chapters: report.coverage.totalChapters,
        notes_generated: report.coverage.notesGenerated,
        flashcards_decks: report.coverage.flashcardsDecks,
        tested_chapters: report.chapters
          .filter((c) => c.tested)
          .map((c) => ({ number: c.number, title: c.title, mastery: c.mastery })),
      }
      const res = await getStudyPlan(facts)
      setPlan(res.plan || '')
      setPlanStatus('idle')
    } catch (e) {
      setPlanError(e.message || 'Could not generate a study plan right now.')
      setPlanStatus('error')
    }
  }

  const { coverage } = report

  return (
    <div className="h-full overflow-y-auto p-6">
      <div className="max-w-3xl mx-auto">
        {/* Headline */}
        <div className="bg-surface border border-bg rounded-lg p-5 mb-5">
          <div className="flex items-start justify-between flex-wrap gap-4">
            <div>
              <div className="text-xs uppercase tracking-wider text-texts">
                Study report
              </div>
              <div className="font-display text-lg font-semibold mt-1">
                {report.bookTitle}
              </div>
            </div>
            <div className="text-right">
              <div className="text-xs uppercase tracking-wider text-texts">Grasp</div>
              <div className={`text-4xl font-semibold mt-1 ${BAND_TEXT[report.graspBand]}`}>
                {formatPct(report.grasp)}
              </div>
              <div className={`text-xs ${BAND_TEXT[report.graspBand]}`}>
                {bandLabel(report.graspBand)}
              </div>
            </div>
          </div>
          <div className="flex items-center gap-6 mt-4 text-sm text-texts">
            <span>
              <span className="text-arcade font-pixel text-[11px]">LV.{report.level}</span>{' '}
              <span className="text-texts">{report.xp} XP</span>
              {report.span ? ` (${report.intoLevel} / ${report.span} to next)` : ''}
            </span>
          </div>
        </div>

        {/* Coverage */}
        <div className="bg-surface border border-bg rounded-lg p-5 mb-5">
          <div className="text-xs uppercase tracking-wider text-texts mb-3">Coverage</div>
          <div className="grid grid-cols-3 gap-4 text-center">
            <div>
              <div className="text-2xl font-semibold text-mastery">
                {coverage.chaptersTested}
                <span className="text-sm text-texts">/{coverage.totalChapters}</span>
              </div>
              <div className="text-xs text-texts">Chapters tested</div>
            </div>
            <div>
              <div className="text-2xl font-semibold text-textp">
                {coverage.notesGenerated ? 'Yes' : 'No'}
              </div>
              <div className="text-xs text-texts">Notes generated</div>
            </div>
            <div>
              <div className="text-2xl font-semibold text-textp">
                {coverage.flashcardsDecks}
              </div>
              <div className="text-xs text-texts">Flashcard decks</div>
            </div>
          </div>
        </div>

        {/* Per-chapter mastery */}
        <div className="bg-surface border border-bg rounded-lg p-5 mb-5">
          <div className="text-xs uppercase tracking-wider text-texts mb-3">
            Mastery by chapter
          </div>
          <ul className="space-y-3">
            {report.chapters.map((c) => (
              <li key={c.number}>
                <div className="flex items-center justify-between gap-3 text-sm">
                  <span className="text-textp">
                    <span className="font-pixel text-[8px] text-texts mr-2">
                      CH.{c.number}
                    </span>
                    {c.title}
                  </span>
                  <span className={`shrink-0 ${BAND_TEXT[c.band]}`}>
                    {c.tested ? formatPct(c.mastery) : bandLabel('untested')}
                  </span>
                </div>
                <div className="h-1.5 bg-bg rounded mt-1.5 overflow-hidden">
                  <div
                    className={`h-full ${BAND_BAR[c.band]}`}
                    style={{ width: `${c.tested ? c.mastery : 0}%` }}
                  />
                </div>
              </li>
            ))}
          </ul>
        </div>

        {/* Strongest / weakest */}
        {(report.strongest || report.weakest.length > 0) && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mb-5">
            {report.strongest && (
              <div className="bg-surface border border-bg rounded-lg p-4">
                <div className="text-xs uppercase tracking-wider text-texts mb-1">
                  Strongest
                </div>
                <div className="text-sm text-textp">
                  Chapter {report.strongest.number}: {report.strongest.title}
                </div>
                <div className="text-pass text-sm">{formatPct(report.strongest.mastery)}</div>
              </div>
            )}
            {report.weakest.length > 0 && (
              <div className="bg-surface border border-bg rounded-lg p-4">
                <div className="text-xs uppercase tracking-wider text-texts mb-1">
                  Needs work
                </div>
                <ul className="text-sm text-textp space-y-1">
                  {report.weakest.map((c) => (
                    <li key={c.number} className="flex justify-between gap-2">
                      <span>
                        Chapter {c.number}: {c.title}
                      </span>
                      <span className="text-fail">{formatPct(c.mastery)}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}

        {/* Recommendations */}
        {report.recommendations.length > 0 && (
          <div className="bg-surface border border-bg rounded-lg p-5 mb-5">
            <div className="text-xs uppercase tracking-wider text-texts mb-3">
              What to do next
            </div>
            <ul className="space-y-2 text-sm text-textp">
              {report.recommendations.map((r, i) => (
                <li key={i} className="flex gap-2">
                  <span className="text-accent">-</span>
                  <span>{r}</span>
                </li>
              ))}
            </ul>
          </div>
        )}

        {/* Optional LLM study plan */}
        <div className="bg-surface border border-bg rounded-lg p-5 mb-5">
          <div className="flex items-center justify-between gap-3 mb-2">
            <div className="text-xs uppercase tracking-wider text-texts">
              Personalized study plan
            </div>
            <button
              onClick={runPlan}
              disabled={planStatus === 'loading'}
              className="px-3 py-1.5 text-xs bg-bg hover:bg-accent/20 border border-bg rounded no-print disabled:opacity-50"
            >
              {planStatus === 'loading'
                ? 'Writing...'
                : plan
                  ? 'Regenerate'
                  : 'Get a personalized study plan'}
            </button>
          </div>
          {planStatus === 'error' && (
            <div className="text-fail text-sm">{planError}</div>
          )}
          {plan && planStatus !== 'error' && (
            <>
              <p className="text-sm text-textp leading-relaxed whitespace-pre-line">{plan}</p>
              <div className="text-[11px] text-texts mt-2">
                Estimated by AI, grounded in your numbers.
              </div>
            </>
          )}
          {!plan && planStatus === 'idle' && (
            <div className="text-sm text-texts">
              A short, personalized plan written from the numbers above.
            </div>
          )}
        </div>

        <button
          onClick={() => window.print()}
          className="px-3 py-1.5 text-xs bg-bg hover:bg-accent/20 border border-bg rounded no-print"
        >
          Print or save as PDF
        </button>
      </div>
    </div>
  )
}
