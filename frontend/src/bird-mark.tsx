import { Link } from "react-router";
import { idleEyes, idlePath } from "./bird-art";

export function BirdMark({ logo = false }: { logo?: boolean }) {
  return <svg className="bird-mark" data-bird-logo={logo || undefined} viewBox="0 0 108 100" aria-hidden="true">
    <path className="bird-body" d={idlePath} fillRule="evenodd" />
    <path className="bird-fill" />
    <path className="bird-cutout" />
    <path className="bird-detail" />
    {[0, 4].map((i) => <rect key={i} className="bird-eye"
      x={idleEyes[i] - idleEyes[i + 2]} y={idleEyes[i + 1] - idleEyes[i + 3]}
      width={idleEyes[i + 2] * 2} height={idleEyes[i + 3] * 2} rx={3} />)}
  </svg>;
}

export function BrandLink({ to, logo = true }: { to: string; logo?: boolean }) {
  return <Link className="wordmark" to={to} aria-label="Tori"><BirdMark logo={logo} /><span>Tori</span></Link>;
}
