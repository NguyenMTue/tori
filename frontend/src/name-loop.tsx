// After React Bits LogoLoop (https://reactbits.dev), rewritten as a CSS loop of names; see THIRD_PARTY.md.
import { useState, type CSSProperties } from "react";

/** A strip of names that runs sideways. It stops on the button, on hover, on focus and for reduced motion. */
export function NameLoop({ names, label, pause, play }: { names: string[]; label: string; pause: string; play: string }) {
  const [paused, setPaused] = useState(false);
  return <div className="name-loop" data-paused={paused || undefined} style={{ "--seconds": `${names.length * 2.5}s` } as CSSProperties}>
    <div className="name-loop-window">
      <div>
        {/* The second list only fills the gap while the first scrolls out. */}
        {[false, true].map((copy) => <ul key={String(copy)} aria-label={copy ? undefined : label} aria-hidden={copy || undefined}>
          {names.map((name) => <li key={name}>{name}</li>)}
        </ul>)}
      </div>
    </div>
    <button type="button" onClick={() => setPaused(!paused)}>{paused ? play : pause}</button>
  </div>;
}
