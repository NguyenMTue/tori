// Cut-out product photos in public/cutouts. Bikes also have 280 and 600 px copies.
// ground, rear and front are shares of the photo: where the tyres touch the floor and where each axle is.
export type Cutout = { w: number; h: number; ground?: number; rear?: number; front?: number };

export const cutouts: Record<string, Cutout> = {
  "bell-sidetrack-2": { w: 640, h: 435 },
  "brompton-c-line-4-speed": { w: 944, h: 696, ground: 0.9885, rear: 0.1568, front: 0.8512 },
  "camelbak-podium-620": { w: 640, h: 807 },
  "canyon-endurace-cf-6": { w: 1040, h: 623, ground: 0.9888, rear: 0.2053, front: 0.7942 },
  "canyon-grizl-6": { w: 1054, h: 619, ground: 0.9887, rear: 0.2021, front: 0.7984 },
  "canyon-neuron-5": { w: 1115, h: 602, ground: 0.9867, rear: 0.1937, front: 0.8058 },
  "canyon-precede-on-comfort-5": { w: 1039, h: 634, ground: 0.9874, rear: 0.1838, front: 0.8157 },
  "canyon-strive-on-cfr": { w: 1125, h: 627, ground: 0.9936, rear: 0.1764, front: 0.8098 },
  "fizik-kudo-mips": { w: 640, h: 759 },
  "fizik-tempo-argo-r3": { w: 640, h: 376 },
  "fizik-tempo-bondcush": { w: 572, h: 767 },
  "giant-control-mini-road": { w: 640, h: 355 },
  "giant-control-tower-1": { w: 130, h: 382 },
  "giant-defy-advanced-2": { w: 1200, h: 744, ground: 0.9898, rear: 0.2065, front: 0.7943 },
  "giant-escape-disc-2": { w: 804, h: 464, ground: 0.9784, rear: 0.2021, front: 0.8004 },
  "giant-escape-fender-set": { w: 640, h: 602 },
  "giant-flex-key-coil-10": { w: 474, h: 331 },
  "giant-gateway-sidecar": { w: 200, h: 383 },
  "giant-path-mips": { w: 640, h: 364 },
  "giant-podium-gel-gloves": { w: 255, h: 331 },
  "giant-race-day-short-sleeve-jersey": { w: 220, h: 328 },
  "giant-race-day-socks": { w: 237, h: 373 },
  "giant-recon-hl-900": { w: 235, h: 203 },
  "giant-recon-tl-100": { w: 271, h: 224 },
  "giant-relay-mips": { w: 495, h: 332 },
  "giant-rev-pro": { w: 437, h: 287 },
  "giant-surelock-flex-combo-8": { w: 355, h: 325 },
  "giant-talon-1": { w: 772, h: 410, ground: 0.9829, rear: 0.2008, front: 0.7953 },
  "giant-talon-20-lite": { w: 772, h: 434, ground: 0.9839, rear: 0.1891, front: 0.8096 },
  "giant-tire-lever-set": { w: 88, h: 387 },
  "giant-transfer-long-sleeve-jersey": { w: 276, h: 320 },
  "giant-tubeless-tire-installation-tool": { w: 435, h: 260 },
  "giant-ultra-light-pedals": { w: 585, h: 484 },
  "giant-uniclip-seat-bag": { w: 414, h: 308 },
  "liv-devote-2": { w: 771, h: 425, ground: 0.9835, rear: 0.2088, front: 0.7925 },
  "liv-rev-mips": { w: 372, h: 204 },
  "liv-rosa-short-sleeve-jersey": { w: 208, h: 313 },
  "liv-zorya-long-finger-gloves": { w: 295, h: 290 },
  "maxxis-ikon-29x2-20": { w: 401, h: 776 },
  "maxxis-pursuer-700x28c": { w: 640, h: 702 },
  "sahoo-12-in-1-multi-tool": { w: 640, h: 451 },
  "sahoo-le-saddle-bag": { w: 640, h: 375 },
  "specialized-chisel-comp": { w: 1200, h: 670, ground: 0.9887, rear: 0.193, front: 0.8046 },
  "specialized-diverge-4-pro-ltd-sram-red-xplr": { w: 1200, h: 687, ground: 0.989, rear: 0.2034, front: 0.7974 },
  "specialized-p-4": { w: 1200, h: 702, ground: 0.9892, rear: 0.1958, front: 0.8018 },
  "specialized-sirrus-x-2-0": { w: 1200, h: 690, ground: 0.989, rear: 0.2009, front: 0.7959 },
  "specialized-tarmac-sl9-comp-shimano-105-di2": { w: 1200, h: 733, ground: 0.9897, rear: 0.2059, front: 0.7953 },
  "sram-xx-sl-eagle-transmission-chain": { w: 640, h: 596 },
  "topeak-cagemount": { w: 640, h: 821 },
  "trek-checkpoint-alr-5-gen-3": { w: 1200, h: 694, ground: 0.996, rear: 0.2051, front: 0.7955 },
  "trek-domane-al-2-gen-4": { w: 1200, h: 706, ground: 0.9951, rear: 0.2057, front: 0.7946 },
  "trek-fx-2-gen-4": { w: 1200, h: 672, ground: 0.9948, rear: 0.2098, front: 0.8023 },
  "trek-marlin-6-gen-3": { w: 1200, h: 643, ground: 0.9924, rear: 0.2042, front: 0.7996 },
  "trek-precaliber-20-7-speed": { w: 1200, h: 698, ground: 0.9914, rear: 0.1888, front: 0.8083 },
  "wahoo-elemnt-bolt-3": { w: 332, h: 570 },
  "wahoo-rpm-cadence-sensor": { w: 427, h: 347 },
};

export type BikeCutout = Required<Cutout>;

export function bikeCutout(slug: string): BikeCutout | undefined {
  const { ground, rear, front, ...size } = cutouts[slug] ?? {};
  if (ground && rear && front) return { ...size, ground, rear, front } as BikeCutout;
}
