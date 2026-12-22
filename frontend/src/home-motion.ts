import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import Lenis from "lenis";

export type HomeMotion = { ride: (index: number, instant?: boolean) => void; stop: () => void };

type Stage = {
  /** How many bikes are on the wheel. */
  bikes: () => number;
  /** Turn the wheel; 0 puts the first bike on top, 1 the second. */
  turn: (position: number) => void;
  turnGear: (degrees: number) => void;
  /** The wheel sizes came into view: show them one after another. */
  rollSizes: () => void;
};

// Each bike stands still for 14% of the scroll at both ends of its turn.
function held(progress: number) {
  const index = Math.floor(progress);
  const part = gsap.utils.clamp(0, 1, (progress - index - .14) / .72);
  return index + (part < .5 ? 4 * part ** 3 : 1 - (-2 * part + 2) ** 3 / 2);
}

export function startHomeMotion(home: HTMLElement, stage: Stage): HomeMotion {
  gsap.registerPlugin(ScrollTrigger);
  const lenis = new Lenis({
    lerp: .11,
    autoRaf: false,
    // Sheets and the phone menu open next to #root and scroll by themselves.
    prevent: (node) => node.parentElement === document.body && node.id !== "root",
  });
  const tick = (seconds: number) => lenis.raf(seconds * 1000);
  lenis.on("scroll", ScrollTrigger.update);
  gsap.ticker.add(tick);
  gsap.ticker.lagSmoothing(0);

  let ride: ScrollTrigger | undefined;
  const context = gsap.context((self) => {
    const find = (selector: string) => self.selector!(selector) as Element[];
    ride = ScrollTrigger.create({
      trigger: ".ride", start: "top top", end: "bottom bottom",
      onUpdate: ({ progress }) => stage.turn(held(progress * (stage.bikes() - 1))),
    });
    ScrollTrigger.create({
      trigger: ".orbit", start: "top bottom", end: "bottom top",
      onUpdate: ({ progress }) => stage.turnGear(-34 + progress * 90),
    });
    if (find(".scale").length) ScrollTrigger.create({ trigger: ".scale", start: "top 72%", once: true, onEnter: stage.rollSizes });
    gsap.fromTo(".porthole img", { rotation: -10, scale: 1.12 }, {
      rotation: 0, scale: 1, ease: "none", scrollTrigger: { trigger: ".porthole", start: "top bottom", end: "bottom 60%", scrub: .6 },
    });
    for (const wheel of find(".twin-wheel")) gsap.fromTo(wheel, { rotation: -200, svgOrigin: wheel.getAttribute("data-axle")! }, {
      rotation: 0, ease: "none", scrollTrigger: { trigger: ".twin", start: "top bottom", end: "bottom bottom", scrub: .6 },
    });
    for (const line of find(".twin-line") as SVGGeometryElement[]) {
      const length = line.getTotalLength();
      gsap.fromTo(line, { strokeDasharray: length, strokeDashoffset: length }, {
        strokeDashoffset: 0, ease: "none", scrollTrigger: { trigger: ".twin-bike", start: "top 85%", end: "bottom 98%", scrub: .6 },
      });
    }
  }, home);
  // Text can change the height of the page after it was measured.
  const resized = new ResizeObserver(() => ScrollTrigger.refresh());
  resized.observe(home);

  return {
    ride(index, instant = false) {
      if (!ride) return;
      const target = ride.start + (ride.end - ride.start) * index / Math.max(1, stage.bikes() - 1);
      lenis.scrollTo(target, instant ? { immediate: true, force: true } : { duration: 1.4 });
    },
    stop() {
      resized.disconnect();
      context.revert();
      gsap.ticker.remove(tick);
      lenis.destroy();
    },
  };
}
