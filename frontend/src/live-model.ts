import { useEffect, useState } from "react";
import type { RefObject } from "react";

/** How far each bike's camera stands, so that a viewer 1.6 times the photo shows the bike as large as the photo does. */
export const bikeFieldOfView = "24deg";

/**
 * The products with a 3D model, by the cut-out photo that shows the same colour, with the camera
 * position that looks at the model the way the photo does. The files are public/models/<name>.glb.
 */
export const models: Record<string, string> = {
  "specialized-sirrus-x-2-0": "0deg 90deg 3.86m",
  "liv-zorya-long-finger-gloves": "0deg 90deg auto",
  "sahoo-le-saddle-bag": "55deg 58deg auto",
  "giant-path-mips": "42deg 76deg auto",
  "giant-podium-gel-gloves": "0deg 90deg auto",
  "giant-transfer-long-sleeve-jersey": "18deg 90deg auto",
  "giant-recon-hl-900": "40deg 75deg auto",
  "giant-illuminator-light-combo": "30deg 75deg auto",
  "brompton-c-line-4-speed": "0deg 90deg 4.02m",
  "giant-talon-20-lite": "0deg 90deg 2.93m",
  "specialized-p-4": "0deg 90deg 3.92m",
  "trek-precaliber-20-7-speed": "0deg 90deg 3.02m",
  "brompton-g-line-8-speed": "0deg 90deg 4.47m",
  "canyon-neuron-5": "0deg 90deg 3.95m",
  "canyon-precede-on-comfort-5": "0deg 90deg 4.38m",
  "giant-escape-disc-2": "0deg 90deg 3.85m",
  "specialized-chisel-comp": "0deg 90deg 4.04m",
  "trek-fx-2-gen-4": "0deg 90deg 3.75m",
  "trek-domane-al-2-gen-4": "0deg 90deg 3.76m",
  "giant-defy-advanced-2": "0deg 90deg 3.94m",
  "brompton-electric-c-line-4-speed": "0deg 90deg 3.62m",
  "brompton-p-line-4-speed": "0deg 90deg 4.05m",
  "brompton-t-line-explore-12-speed": "0deg 90deg 3.93m",
  "giant-talon-1": "0deg 90deg 3.82m",
  "trek-marlin-6-gen-3": "0deg 90deg 3.84m",
  "canyon-grizl-6": "0deg 90deg 3.95m",
  "liv-devote-2": "0deg 90deg 3.59m",
  "specialized-diverge-4-pro-ltd-sram-red-xplr": "0deg 90deg 3.78m",
  "specialized-tarmac-sl9-comp-shimano-105-di2": "0deg 90deg 3.83m",
  "canyon-endurace-cf-6": "0deg 90deg 3.83m",
  "trek-checkpoint-alr-5-gen-3": "0deg 90deg 3.81m",
  "fizik-tempo-argo-r3": "0deg 15deg auto",
  "fizik-tempo-bondcush": "60deg 80deg auto",
  "wahoo-elemnt-bolt-3": "0deg 90deg auto",
  "fizik-kudo-mips": "0deg 80deg auto",
  "giant-recon-tl-100": "60deg 80deg auto",
  "topeak-cagemount": "20deg 80deg auto",
  "bontrager-handlebar-water-bottle-cage-clamp": "0deg 75deg auto",
  "camelbak-podium-620": "0deg 80deg auto",
  "giant-control-mini-road": "0deg 75deg auto",
  "giant-control-tower-1": "0deg 80deg auto",
  "giant-escape-fender-set": "0deg 80deg auto",
  "giant-flex-key-coil-10": "10deg 75deg auto",
  "giant-surelock-flex-combo-8": "0deg 80deg auto",
  "giant-gateway-sidecar": "0deg 80deg auto",
  "giant-tire-lever-set": "0deg 85deg auto",
  "giant-tubeless-tire-installation-tool": "0deg 70deg auto",
  "giant-ultra-light-pedals": "60deg 65deg auto",
  "maxxis-ikon-29x2-20": "30deg 75deg auto",
  "maxxis-pursuer-700x28c": "30deg 75deg auto",
  "sahoo-12-in-1-multi-tool": "0deg 80deg auto",
  "sram-xx-sl-eagle-transmission-chain": "0deg 70deg auto",
  "wahoo-rpm-cadence-sensor": "0deg 85deg auto",
  "giant-race-day-socks": "0deg 85deg auto",
};

export const modelPath = (name: string) => `/models/${name}.glb`;

/** The visitor asked the browser to save data (Chromium only; the others never say so). */
export const savesData = () => !!(navigator as Navigator & { connection?: { saveData?: boolean } }).connection?.saveData;

/** Whether the element is on the screen or within half a screen of it; undefined until the browser has said. */
export function useNear(element: RefObject<Element | null>) {
  const [near, setNear] = useState<boolean>();
  useEffect(() => {
    if (!element.current) return;
    const observer = new IntersectionObserver((entries) => setNear(entries.at(-1)!.isIntersecting), { rootMargin: "50% 0px" });
    observer.observe(element.current);
    return () => observer.disconnect();
  }, [element]);
  return near;
}

/** Loads the 3D viewer. A model that leaves the page also leaves the memory. */
export async function loadModelViewer() {
  // The models are Draco-compressed; the decoder is served from this host because the CSP blocks the default CDN.
  // Each new <model-viewer> resets the decoder path from this global, so the static setter alone does not hold.
  const config = self as typeof self & { ModelViewerElement?: { dracoDecoderLocation?: string } };
  config.ModelViewerElement = { ...config.ModelViewerElement, dracoDecoderLocation: "/draco/" };
  const { ModelViewerElement } = await import("@google/model-viewer");
  ModelViewerElement.modelCacheSize = 0;
}

let closeLast: (() => void) | undefined;

/** One 3D scene at a time: opening one closes the one before it. */
export function claimStage(close: () => void) {
  closeLast?.();
  closeLast = close;
  return () => { if (closeLast === close) closeLast = undefined; };
}
