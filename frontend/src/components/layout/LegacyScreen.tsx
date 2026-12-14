import type { ReactNode } from "react";
import { Screen } from "./Screen";

/** A screen whose content still uses the earlier styles. Removed once every screen has moved. */
export function LegacyScreen({ title, back = true, children }: { title: string; back?: string | true | false; children: ReactNode }) {
  return (
    <Screen title={title} back={back || undefined}>
      <div className="legacy">{children}</div>
    </Screen>
  );
}
