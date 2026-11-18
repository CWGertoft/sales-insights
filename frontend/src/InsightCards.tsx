import { type BusinessInsight, type SupportingMetric } from './ai'
import { formatMoney, formatNumber } from './dashboardApi'
import { ResponseText } from './ResponsePresentation'

const TYPE_LABELS: Record<BusinessInsight['insight_type'], string> = {
  growth_opportunity: 'Growth opportunity',
  performance_risk: 'Performance risk',
  sales_trend: 'Sales trend',
  store_performance_gap: 'Store performance gap',
  product_opportunity: 'Product opportunity',
}

function metricValue(metric: SupportingMetric): string {
  if (metric.unit === 'SEK') return formatMoney(metric.value)
  if (metric.unit === 'percent') {
    const value = Number(metric.value)
    return `${value > 0 ? '+' : ''}${value} %`
  }
  return `${formatNumber(Number(metric.value))} ${metric.unit}`
}

export function InsightCards({ insights }: { insights: BusinessInsight[] }) {
  return <section className="insight-group" aria-label="Business insights">
    {insights.map((insight, index) => <article className="insight-card" key={`${insight.title}-${index}`}>
      <header className="insight-header">
        <div><span>{TYPE_LABELS[insight.insight_type]}</span><h2>{insight.title}</h2></div>
      </header>
      <dl className="insight-metrics">
        {insight.supporting_metrics.map((metric, metricIndex) => <div key={`${metric.label}-${metricIndex}`}>
          <dt>{metric.label}</dt>
          <dd className={metric.label === 'Revenue change'
            ? Number(metric.value) < 0 ? 'metric-negative' : Number(metric.value) > 0 ? 'metric-positive' : undefined
            : undefined}>{metricValue(metric)}</dd>
          {metric.context && <small>{metric.context}</small>}
        </div>)}
      </dl>
      <div className="insight-sections">
        <section><h3>Observation</h3><ResponseText content={insight.observation} /></section>
        <section><h3>Business impact</h3><ResponseText content={insight.business_impact} /></section>
        <section><h3>Possible explanation</h3><ResponseText content={insight.possible_explanation} /></section>
        <section className="insight-action"><h3>Recommended action</h3><ResponseText content={insight.recommended_action} /></section>
      </div>
    </article>)}
  </section>
}
