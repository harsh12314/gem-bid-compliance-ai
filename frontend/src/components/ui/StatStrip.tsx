export interface StatItem {
  label: string;
  value: number | string;
}

export function StatStrip({ items }: { items: StatItem[] }) {
  return (
    <section className="stats-strip" aria-label="Summary statistics">
      {items.map((item) => (
        <div className="stat-item" key={item.label}>
          <div className="stat-value">{item.value}</div>
          <div className="stat-label">{item.label}</div>
        </div>
      ))}
    </section>
  );
}
