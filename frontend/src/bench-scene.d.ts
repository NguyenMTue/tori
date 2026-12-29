import type { Mount, Preview } from "./bench-data";

export interface BenchScene {
  update(): void;
  rotate(): void;
  dispose(): void;
}

export function openScene(host: HTMLElement, options: {
  manual: boolean;
  startedAt?: number;
  current(): { mounted: ReadonlySet<Mount | Preview>; reduced: boolean; focus?: Mount; preview?: Preview };
  lost(): void;
}): Promise<BenchScene | undefined>;
