import type { Preview } from "./bench-data";

export interface BenchScene {
  update(): void;
  rotate(): void;
  dispose(): void;
}

export function openScene(host: HTMLElement, options: {
  manual: boolean;
  slug: string;
  signal: AbortSignal;
  startedAt?: number;
  current(): { lamp: boolean; rear_light: boolean; reduced: boolean; preview?: Preview };
  lampUnavailable(light: Preview): void;
  lost(): void;
}): Promise<BenchScene | undefined>;
