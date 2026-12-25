// The picture on the home page: a pan of dal seen from above, with what goes into it.
const round = (n: number) => Math.round(n * 10) / 10;
/** Spreads n things evenly over a disc, the way seeds sit in a sunflower. */
const spread = (n: number, size: number, turn = 0) => Array.from({ length: n }, (_, i) => {
  const r = size * Math.sqrt((i + 0.5) / n), a = i * 2.39996 + turn;
  return { x: round(r * Math.cos(a)), y: round(r * Math.sin(a)), turn: round((i * 67) % 360), i };
});

function Bowl({ x, y, r, fill, light, children }: { x: number; y: number; r: number; fill: string; light: string; children?: React.ReactNode }) {
  return (
    <g transform={`translate(${x} ${y})`}>
      <circle cx={r * 0.16} cy={r * 0.2} r={r} className="cast" />
      <circle r={r} fill="url(#steel)" /><circle r={r * 0.86} fill="#7c868c" /><circle r={r * 0.8} fill={fill} />
      <path d={`M${-r * 0.55} ${-r * 0.1}a${r * 0.56} ${r * 0.56} 0 0 1 ${r * 0.8} ${-r * 0.42}`} fill="none" stroke={light} strokeWidth={r * 0.13} strokeLinecap="round" opacity="0.75" />
      {children}
    </g>
  );
}

export function Pan() {
  return (
    <svg className="pan" viewBox="0 0 760 700" role="img" aria-label="A pan of yellow dal topped with dark fried onions, with small bowls of turmeric, chilli and salt around it">
      <defs>
        <linearGradient id="steel" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#f3f5f5" /><stop offset="1" stopColor="#9aa5ab" /></linearGradient>
        <linearGradient id="iron" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#4b4850" /><stop offset="1" stopColor="#1f1d22" /></linearGradient>
        <radialGradient id="dal" cx="0.38" cy="0.34" r="0.75"><stop offset="0" stopColor="#ffcf4d" /><stop offset="1" stopColor="#e39a1c" /></radialGradient>
      </defs>
      <g transform="translate(400 350)">
        <ellipse cx="26" cy="36" rx="292" ry="290" className="cast" />
        <g transform="rotate(38)"><rect x="262" y="-30" width="250" height="68" rx="30" className="cast" /><rect x="262" y="-34" width="250" height="60" rx="28" fill="#2a272d" /><rect x="280" y="-24" width="212" height="9" rx="4" fill="#5a5660" /></g>
        <circle r="284" fill="url(#iron)" /><circle r="258" fill="#17151a" /><circle r="246" fill="url(#dal)" />
        <path d="M-150-120c70-74 190-84 262-18" fill="none" stroke="#ffe79b" strokeWidth="16" strokeLinecap="round" opacity="0.8" />
        <path d="M-196 60c18 60 62 106 120 128" fill="none" stroke="#c97d10" strokeWidth="12" strokeLinecap="round" opacity="0.55" />
        {spread(70, 226, 1).map((p) => <circle key={p.i} cx={p.x} cy={p.y} r={p.i % 3 ? 5 : 7} fill="#ffdf84" opacity="0.85" />)}
        {spread(34, 150).map((p) => (
          <g key={p.i} transform={`translate(${p.x} ${p.y}) rotate(${p.turn})`} fill="none" strokeLinecap="round">
            <path d="M-26 9q26-32 52 0" stroke="#3f1b06" strokeWidth="13" transform="translate(3 5)" opacity="0.35" />
            <path d="M-26 9q26-32 52 0" stroke={p.i % 3 ? "#7a3b10" : "#944a14"} strokeWidth="12" />
            <path d="M-20 3q20-22 38-2" stroke="#c4712a" strokeWidth="3" />
          </g>
        ))}
        {spread(44, 205, 2).map((p) => <ellipse key={p.i} cx={p.x} cy={p.y} rx="7" ry="2.8" fill="#43260c" transform={`rotate(${p.turn} ${p.x} ${p.y})`} />)}
        {spread(9, 188, 0.6).map((p) => (
          <g key={p.i} transform={`translate(${p.x} ${p.y}) rotate(${p.turn})`}>
            <path d="M0 20C-4 6-24 8-22-8c8-6 14 0 16 2C-8-20 8-20 6-6c4-4 12-6 16 2C24 8 4 6 0 20z" fill="#2f7d46" /><path d="M0 16V-8" stroke="#8fcf8a" strokeWidth="2" />
          </g>
        ))}
      </g>
      <Bowl x={92} y={128} r={78} fill="#e8a200" light="#ffd45e" />
      <Bowl x={70} y={330} r={56} fill="#b5321f" light="#e8735c" />
      <Bowl x={122} y={560} r={84} fill="#f6f3ec" light="#ffffff">
        <path d="M-18-20c26-18 58 8 40 34-14 22-52 20-56-4-2-14 4-24 16-30z" fill="#dcd6c8" />
      </Bowl>
    </svg>
  );
}
