import { Fragment } from 'react'
import type { QuestionResponse, SalesSummary } from './ai'
import { formatDate, formatMoney, formatNumber } from './dashboardApi'
import { overviewTextParts, overviewValues } from './overviewFormatting'

const sentenceSegmenter = typeof Intl.Segmenter === 'function'
  ? new Intl.Segmenter('en', { granularity: 'sentence' }) : null

export function ResponseText({ content, overview = false, values = [] }: {
  content: string; overview?: boolean; values?: ReturnType<typeof overviewValues>
}) {
  // Separate long analytical prose at sentence boundaries without interpreting its numbers.
  const paragraphs = content.split(/\n\s*\n/).flatMap((paragraph) =>
    overview && paragraph.length > 200 && !paragraph.includes('\n') && sentenceSegmenter
      ? Array.from(sentenceSegmenter.segment(paragraph), ({ segment }) => segment)
      : [paragraph]).flatMap((paragraph) => overview && paragraph.length > 200 && paragraph.includes(';')
        ? paragraph.split(';').map((section, index, sections) => section + (index < sections.length - 1 ? ';' : ''))
        : [paragraph])
  return <div className="response-text">
    {paragraphs.map((paragraph, index) => <p key={index}>
      {paragraph.split(/(\*\*[^*\n]+\*\*)/).map((part, partIndex) => {
        const bold = part.startsWith('**') && part.endsWith('**')
        return <Fragment key={partIndex}>{overviewTextParts(bold ? part.slice(2, -2) : part, values)
          .map((item, itemIndex) => bold || item.metric ? <strong key={itemIndex}>{item.text}</strong> : item.text)}</Fragment>
      })}
    </p>)}
  </div>
}

function BrandChips({ brands }: { brands: string[] }) {
  return <span className="scope-chips">
    {brands.map((brand) => <span className="scope-chip" key={brand}>{brand}</span>)}
    {brands.length === 0 && 'None assigned'}
  </span>
}

export function ResponseOverview({ content, response }: { content: string; response: QuestionResponse }) {
  const visual = response.blocks.find((block) => block.type === 'chart' || block.type === 'table')
  const brands = response.applied_scope?.brands ?? response.summary?.brands ??
    (visual?.type === 'chart' ? visual.data.brands : visual?.type === 'table' ? visual.brands : [])
  return <section className="response-overview" aria-label="Overview">
    <h2>Overview</h2>
    {brands.length > 0 && <BrandChips brands={brands} />}
    <ResponseText content={content} overview values={overviewValues(response)} />
  </section>
}

function Period({ startDate, endDate }: { startDate: string; endDate: string }) {
  return <><time dateTime={startDate}>{formatDate(startDate)}</time> – <time dateTime={endDate}>{formatDate(endDate)}</time></>
}

export function ResponseSummary({ summary, scope }: {
  summary: SalesSummary; scope: QuestionResponse['applied_scope']
}) {
  const samePeriod = summary.start_date === scope?.start_date && summary.end_date === scope.end_date
  const sameBrands = scope && summary.brands.length === scope.brands.length &&
    summary.brands.every((brand) => scope.brands.includes(brand))
  return <section className="response-summary" aria-label="Sales overview">
    <dl className="answer-facts">
      <div className="answer-metric answer-metric--primary"><dt>Revenue</dt><dd>{formatMoney(summary.revenue_sek)}</dd></div>
      <div className="answer-metric"><dt>Units sold</dt><dd>{formatNumber(summary.units_sold)}</dd></div>
    </dl>
    {(!samePeriod || !sameBrands) && <dl className="summary-context">
      {!samePeriod && <div><dt>Period</dt><dd><Period startDate={summary.start_date} endDate={summary.end_date} /></dd></div>}
      {!sameBrands && <div><dt>Brands</dt><dd>{summary.brands.join(', ') || 'None assigned'}</dd></div>}
    </dl>}
  </section>
}

export function ResponseScope({ scope }: { scope: NonNullable<QuestionResponse['applied_scope']> }) {
  return <details className="applied-scope" aria-label="Analysis scope" open>
    <summary><span>Analysis scope</span><span className="scope-inclusivity">All dates inclusive</span>
      <svg className="scope-chevron" viewBox="0 0 20 20" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><path d="m5 7 5 5 5-5" /></svg>
    </summary>
    <dl className="scope-details">
      <div className="scope-brands"><dt>Brands</dt><dd><BrandChips brands={scope.brands} /></dd></div>
      <div><dt>Selected period</dt><dd><Period startDate={scope.start_date} endDate={scope.end_date} /></dd></div>
      {scope.previous_start_date && <div><dt>Comparison period <span>(preceding equal-length)</span></dt><dd>
        {scope.previous_end_date
          ? <Period startDate={scope.previous_start_date} endDate={scope.previous_end_date} />
          : <time dateTime={scope.previous_start_date}>{formatDate(scope.previous_start_date)}</time>}
      </dd></div>}
      {Object.entries(scope.filters).map(([key, value]) => <div key={key}>
        <dt>{key.replace('_id', '').replaceAll('_', ' ')}</dt><dd>{value}</dd>
      </div>)}
    </dl>
  </details>
}
