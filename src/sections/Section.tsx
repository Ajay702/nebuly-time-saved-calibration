import type { ReactNode } from "react";

export function Section({ id, step, title, lede, children }: { id: string; step: string; title: string; lede: ReactNode; children: ReactNode }) {
  return (
    <section id={id} className="border-t border-line py-12">
      <div className="mb-7 max-w-[760px]">
        <p className="mb-1 text-sm text-faint">{step}</p>
        <h2 className="text-[22px] font-semibold leading-snug tracking-[-0.01em]">{title}</h2>
        <p className="mt-2 text-muted">{lede}</p>
      </div>
      {children}
    </section>
  );
}

export function Stat({ label, value, note }: { label: string; value: ReactNode; note?: ReactNode }) {
  return (
    <div>
      <p className="text-sm text-muted">{label}</p>
      <p className="tabular mt-0.5 text-[22px] font-semibold tracking-[-0.01em]">{value}</p>
      {note && <p className="mt-0.5 text-sm text-faint">{note}</p>}
    </div>
  );
}
