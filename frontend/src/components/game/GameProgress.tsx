import type { ReactNode } from "react";
import type { Progress } from "../../gameProgress";
import { Icon } from "../ui/Icon";

/** 試合までの流れ: four steps to kickoff, the one up now highlighted, and what it waits for. */
export function GameProgress({ progress, children }: { progress: Progress; children?: ReactNode }) {
  const { steps, current, tone, title, sub } = progress;
  // The line runs up to the first step not done yet (a seat can be done while 募集 is not).
  const lead = steps.findIndex((s) => s.state !== "done");
  const filled = lead === -1 ? steps.length : lead;
  return (
    <section className={`card progress tone-${tone}`} aria-label="試合までの流れ">
      <div className="row between">
        <span className="strong">試合までの流れ</span>
        <span className="progress-count">STEP {current} / 4</span>
      </div>
      <ol className="progress-steps" style={{ ["--filled" as string]: Math.min(filled, 3) / 3 }}>
        {steps.map((s) => (
          <li key={s.label} className={s.state} aria-current={s.state === "now" ? "step" : undefined}>
            <span className="dot">{s.state === "done" && <Icon name="check" size={12} />}</span>
            {s.label}
          </li>
        ))}
      </ol>
      <div className="progress-note">
        <div className="strong">{title}</div>
        <div className="muted small">{sub}</div>
      </div>
      {children}
    </section>
  );
}
