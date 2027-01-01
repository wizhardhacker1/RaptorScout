const PLOT = "#0F1112";
const GRID = "#22272B";
const MUTE = "#A7AEB3";
const COLORS = ["#56B4E9", "#E69F00", "#009E73", "#F0E442", "#0072B2", "#D55E00", "#CC79A7"];

function points(values: number[], width: number, height: number, left = 28) {
  const max = Math.max(1, ...values);
  const min = Math.min(...values);
  const flat = max === min;
  const plot = width - left - 8;
  return values.map((value, index) => {
    const x = values.length === 1 ? left + plot / 2 : left + (index / (values.length - 1)) * plot;
    const y = flat ? height / 2 : height - 18 - (value / max) * (height - 32);
    return { x, y, value };
  });
}

function Grid({ width, height }: { width: number; height: number }) {
  return (
    <g aria-hidden="true">
      <rect x="0" y="0" width={width} height={height} fill={PLOT} />
      {[0.25, 0.5, 0.75].map((ratio) => {
        const y = Math.round(height * ratio);
        return <line key={y} x1="28" y1={y} x2={width - 8} y2={y} stroke={GRID} strokeWidth="1" strokeDasharray="3 3" />;
      })}
    </g>
  );
}

function Readout({ values }: { values: number[] }) {
  const series = values.length ? values : [0];
  const fmt = (value: number) => (Number.isInteger(value) ? String(value) : value.toFixed(2));
  return (
    <div className="mt-2 flex gap-4 text-xs text-mute">
      <span>MIN {fmt(Math.min(...series))}</span>
      <span>MAX {fmt(Math.max(...series))}</span>
      <span>NOW {fmt(series[series.length - 1])}</span>
    </div>
  );
}

export function AreaChart({ values, labels, label }: { values: number[]; labels?: string[]; label: string }) {
  const width = 520;
  const height = 160;
  const series = values.length ? values : [0];
  const plotted = points(series, width, height);
  const line = plotted.map((point) => `${point.x},${point.y}`).join(" ");
  const area = `28,${height - 18} ${line} ${plotted[plotted.length - 1].x},${height - 18}`;
  return (
    <div>
      <svg className="w-full" viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label}>
        <Grid width={width} height={height} />
        <polygon points={area} fill={COLORS[0]} fillOpacity="0.28" />
        <polyline points={line} fill="none" stroke={COLORS[0]} strokeWidth="2" />
        {labels?.length ? (
          <text x="28" y={height - 4} fill={MUTE} fontSize="10">
            {labels[0]} – {labels[labels.length - 1]}
          </text>
        ) : null}
      </svg>
      <Readout values={series} />
    </div>
  );
}

export function BarChart({ values, labels, label }: { values: number[]; labels: string[]; label: string }) {
  const width = 520;
  const height = 170;
  const series = values.length ? values : [0];
  const max = Math.max(1, ...series);
  const gap = 10;
  const left = 28;
  const barWidth = Math.max(8, (width - left - gap * (series.length + 1)) / series.length);
  return (
    <div>
      <svg className="w-full" viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label}>
        <Grid width={width} height={height} />
        {series.map((value, index) => {
          const h = Math.max(2, (value / max) * (height - 42));
          const x = left + gap + index * (barWidth + gap);
          const y = height - 24 - h;
          return (
            <g key={`${labels[index] || index}`}>
              <rect x={x} y={y} width={barWidth} height={h} fill={COLORS[index % COLORS.length]} />
              <text x={x + barWidth / 2} y={height - 8} textAnchor="middle" fill={MUTE} fontSize="9">
                {(labels[index] || String(value)).slice(0, 16)}
              </text>
            </g>
          );
        })}
      </svg>
      <Readout values={series} />
    </div>
  );
}

export function EmptyChart({ message }: { message: string }) {
  return <p className="mt-3 text-sm text-mute">{message}</p>;
}
