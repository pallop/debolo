import { FASES } from "../api/eventos";

export default function BadgeFase({ fase, className = "" }) {
  const info = FASES[fase] ?? { etiqueta: fase, color: "#8b92a3" };
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium ${className}`}
      style={{ backgroundColor: `${info.color}1f`, color: info.color }}
    >
      <span className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: info.color }} />
      {info.etiqueta}
    </span>
  );
}
