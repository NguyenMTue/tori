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
  current(): { lamp: boolean; reduced: boolean; preview: boolean };
  lampUnavailable(): void;
  lost(): void;
}): Promise<BenchScene | undefined>;
