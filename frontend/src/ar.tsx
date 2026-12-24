import { useEffect, type ReactNode } from "react";
import { createXRStore, useXR, XR, XRDomOverlay } from "@react-three/xr";
import type { Vector3 } from "three";
import { Button } from "./components/ui/button";

// A phone shows the product on the floor and nothing else: no hands, controllers or room scan, whose files would come from a CDN.
const store = createXRStore({
  emulate: false, offerSession: false, enterGrantedSession: false,
  hand: false, controller: false, gaze: false, screenInput: false, transientPointer: false,
  handTracking: false, anchors: false, layers: false, meshDetection: false, planeDetection: false, hitTest: false,
});

/** Call it from a click: the browser asks for the camera. */
export const enterAr = () => store.enterAR();

/** In AR the product stands on the floor, a step and a half in front of the visitor. */
function Floor({ foot, leave, children }: { foot: Vector3; leave: string; children: ReactNode }) {
  const session = useXR((state) => state.session);
  // Leaving the page or the 3D view also leaves AR.
  useEffect(() => () => { void session?.end().catch(() => {}); }, [session]);
  return <>
    <group position={session ? [-foot.x, -foot.y, -1.5 - foot.z] : [0, 0, 0]}>{children}</group>
    <XRDomOverlay className="ar-leave"><Button onClick={() => void session?.end()}>{leave}</Button></XRDomOverlay>
  </>;
}

export function Ar(floor: { foot: Vector3; leave: string; children: ReactNode }) {
  return <XR store={store}><Floor {...floor} /></XR>;
}
