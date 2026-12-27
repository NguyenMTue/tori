// Draws the sample test rides along the streets of the city tiles in public/map, without a network.
//   node map/rides.mjs      (from frontend/; writes src/rides.json and prints the streets of each ride)
// The tiles keep no directions. Those come from one-way-hcmc.json: the ways of OpenStreetMap that carry a direction or
// forbid bicycles, on 2026-12-27, for the box below (Overpass: way[highway][oneway], and roundabouts). Each line is
// a first point and then steps, in 0.00001 degrees of longitude and latitude.
import { openSync, readSync, readFileSync, writeFileSync } from "node:fs";
import { VectorTile } from "@mapbox/vector-tile";
import { PbfReader } from "pbf";
import { PMTiles } from "pmtiles";

const here = (path) => new URL(path, import.meta.url);
const fd = openSync(here("../public/map/hcmc-20261222.pmtiles"), "r");
const tiles = new PMTiles({ getKey: () => "hcmc", getBytes: async (offset, size) => {
  const bytes = Buffer.alloc(size);
  readSync(fd, bytes, 0, size, offset);
  return { data: bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + size) };
} });

const zoom = 14, extent = 4096, world = 2 ** zoom * extent;
const toWorld = ([lng, lat]) => [(lng + 180) / 360 * world, (1 - Math.asinh(Math.tan(lat * Math.PI / 180)) / Math.PI) / 2 * world];
const toEarth = ([x, y]) => [x / world * 360 - 180, Math.atan(Math.sinh(Math.PI * (1 - 2 * y / world))) * 180 / Math.PI];
const metres = (a, b) => {
  const [[w, s], [e, n]] = [toEarth(a), toEarth(b)];
  return Math.hypot((e - w) * Math.cos(s * Math.PI / 180), n - s) * 111_195;
};

/** The part of a leg inside one tile: the margins of neighbouring tiles repeat each other. */
function clip([ax, ay], [bx, by]) {
  let from = 0, to = 1;
  for (const [step, room] of [[ax - bx, ax], [bx - ax, extent - ax], [ay - by, ay], [by - ay, extent - ay]]) {
    if (step === 0) { if (room < 0) return; continue; }
    if (step < 0) from = Math.max(from, room / step);
    else to = Math.min(to, room / step);
  }
  return from < to ? [from, to].map((share) => [ax + (bx - ax) * share, ay + (by - ay) * share]) : undefined;
}

// Streets around the middle of the city: every ride stays inside this box.
const [west, north] = toWorld([106.66, 10.81]), [east, south] = toWorld([106.75, 10.71]);
const legs = [];
for (let x = Math.floor(west / extent); x <= east / extent; x++) for (let y = Math.floor(north / extent); y <= south / extent; y++) {
  const tile = await tiles.getZxy(zoom, x, y);
  const roads = tile && new VectorTile(new PbfReader(new Uint8Array(tile.data))).layers.roads;
  for (let index = 0; roads && index < roads.length; index++) {
    const feature = roads.feature(index), { kind, name = "" } = feature.properties;
    // No bicycles on highways or in the river tunnel.
    if (!(kind === "major_road" || kind === "minor_road") || name.startsWith("Hầm")) continue;
    for (const line of feature.loadGeometry()) for (let at = 1; at < line.length; at++) {
      const inside = clip([line[at - 1].x, line[at - 1].y], [line[at].x, line[at].y]);
      if (!inside) continue;
      const [a, b] = inside.map(([px, py]) => [x * extent + px, y * extent + py]);
      // Alleys are a last resort.
      legs.push({ a, b, name, cost: name.startsWith("Hẻm") ? 4 : kind === "minor_road" && !name ? 2 : 1 });
    }
  }
}

// Which way a street may be ridden: "one" along its line, "both", or "no" bicycles.
const steps = new Map(), wide = 64;
for (const [rule, lines] of Object.entries(JSON.parse(readFileSync(here("one-way-hcmc.json"), "utf-8")))) for (const line of lines) {
  let at = [line[0], line[1]], before = toWorld(at.map((value) => value / 1e5));
  for (let index = 2; index < line.length; index += 2) {
    at = [at[0] + line[index], at[1] + line[index + 1]];
    const after = toWorld(at.map((value) => value / 1e5)), step = { rule, a: before, b: after };
    for (let x = Math.floor(Math.min(before[0], after[0]) / wide) - 1; x <= Math.floor(Math.max(before[0], after[0]) / wide) + 1; x++)
      for (let y = Math.floor(Math.min(before[1], after[1]) / wide) - 1; y <= Math.floor(Math.max(before[1], after[1]) / wide) + 1; y++)
        steps.set(`${x}:${y}`, [...steps.get(`${x}:${y}`) ?? [], step]);
    before = after;
  }
}
/** [there, back]: may a bicycle ride from a to b, and from b to a? The nearest parallel line within five metres says so. */
function allowed(a, b) {
  const middle = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], long = Math.hypot(b[0] - a[0], b[1] - a[1]);
  const metre = 1 / metres([0, middle[1]], [1, middle[1]]);
  let near = 5 * metre, found;
  for (const { rule, a: c, b: d } of steps.get(middle.map((value) => Math.floor(value / wide)).join(":")) ?? []) {
    const [dx, dy] = [d[0] - c[0], d[1] - c[1]], size = dx * dx + dy * dy;
    if (!size || !long) continue;
    const share = Math.max(0, Math.min(1, ((middle[0] - c[0]) * dx + (middle[1] - c[1]) * dy) / size));
    const along = ((b[0] - a[0]) * dx + (b[1] - a[1]) * dy) / long / Math.sqrt(size);
    // A turn away counts as distance: a flyover is not the roundabout under it.
    const gap = Math.hypot(c[0] + share * dx - middle[0], c[1] + share * dy - middle[1]) + 20 * metre * (1 - Math.abs(along));
    if (gap < near && Math.abs(along) > .8) [near, found] = [gap, rule === "no" ? [false, false] : rule === "both" ? [true, true] : [along > 0, along < 0]];
  }
  return found ?? [true, true];
}

// Points closer than about two metres are one junction.
const near = 4, points = [], grid = new Map();
function node(point) {
  const [cx, cy] = point.map((value) => Math.floor(value / near));
  for (let x = cx - 1; x <= cx + 1; x++) for (let y = cy - 1; y <= cy + 1; y++)
    for (const id of grid.get(`${x}:${y}`) ?? []) if (Math.hypot(points[id][0] - point[0], points[id][1] - point[1]) <= near) return id;
  const id = points.push(point) - 1, cell = `${cx}:${cy}`;
  grid.set(cell, [...grid.get(cell) ?? [], id]);
  return id;
}
for (const leg of legs) Object.assign(leg, { from: node(leg.a), to: node(leg.b) });

// A street that ends on another one joins it there. Bridges that only cross share no end, so they stay apart.
const ends = new Map();
for (const { from, to } of legs) for (const id of [from, to]) ends.set(id, (ends.get(id) ?? 0) + 1);
const loose = [...ends].filter(([, count]) => count === 1).map(([id]) => id);
const cellOf = (value) => Math.floor(value / 256), buckets = new Map();
for (const id of loose) {
  const key = points[id].map(cellOf).join(":");
  buckets.set(key, [...buckets.get(key) ?? [], id]);
}
const links = points.map(() => []), arrivals = points.map(() => []);
for (const { from, to, name, cost } of legs) {
  const [a, b] = [points[from], points[to]], [dx, dy] = [b[0] - a[0], b[1] - a[1]], size = dx * dx + dy * dy;
  const on = [[0, from], [1, to]];
  for (let x = cellOf(Math.min(a[0], b[0]) - near); x <= cellOf(Math.max(a[0], b[0]) + near); x++)
    for (let y = cellOf(Math.min(a[1], b[1]) - near); y <= cellOf(Math.max(a[1], b[1]) + near); y++)
      for (const id of buckets.get(`${x}:${y}`) ?? []) {
        const share = size ? ((points[id][0] - a[0]) * dx + (points[id][1] - a[1]) * dy) / size : 0;
        if (share > 0 && share < 1 && id !== from && id !== to && Math.hypot(a[0] + share * dx - points[id][0], a[1] + share * dy - points[id][1]) <= near) on.push([share, id]);
      }
  on.sort((one, two) => one[0] - two[0]);
  for (let at = 1; at < on.length; at++) {
    const [one, two] = [on[at - 1][1], on[at][1]];
    if (one === two) continue;
    const length = metres(points[one], points[two]);
    const [there, back] = allowed(points[one], points[two]);
    for (const [from, to, open] of [[one, two, there], [two, one, back]]) if (open) {
      links[from].push({ to, name, length, cost: length * cost });
      arrivals[to].push(from);
    }
  }
}

// Everything a rider reaches from the store's door and gets back from.
const door = JSON.parse(readFileSync(here("../../backend/data/delivery-routes.json"), "utf-8")).hcmc.store;
const nearest = (place, among) => among.reduce((best, id) => metres(points[id], toWorld(place)) < metres(points[best], toWorld(place)) ? id : best);
const start = nearest(door, points.map((_, id) => id).filter((id) => links[id].length));
const there = new Set([start]), home = new Set([start]);
for (const id of there) for (const { to } of links[id]) there.add(to);
for (const id of home) for (const from of arrivals[id]) home.add(from);
const reached = [...there].filter((id) => home.has(id));

// Either side of a wide street will do, or the ride would cross it and come back to touch the exact point.
const around = (place) => {
  const all = reached.filter((id) => metres(points[id], toWorld(place)) < 60);
  return new Set(all.length ? all : [nearest(place, reached)]);
};

/** Shortest way to any of the ends, dearer over streets already ridden so that a ride comes back another way. */
function way(from, ends, ridden) {
  let to;
  const best = new Map([[from, 0]]), back = new Map(), heap = [[0, from]];
  while (heap.length) {
    const [cost, id] = heap.shift();
    if (ends.has(id)) { to = id; break; }
    if (cost > best.get(id)) continue;
    for (const link of links[id]) {
      const next = cost + link.cost * (ridden.has(`${Math.min(id, link.to)}:${Math.max(id, link.to)}`) ? 3 : 1);
      if (next >= (best.get(link.to) ?? Infinity)) continue;
      best.set(link.to, next);
      back.set(link.to, [id, link]);
      let low = 0, high = heap.length;
      while (low < high) { const middle = (low + high) >> 1; if (heap[middle][0] < next) low = middle + 1; else high = middle; }
      heap.splice(low, 0, [next, link.to]);
    }
  }
  const path = [];
  for (let id = to; id !== from;) { const [before, link] = back.get(id); path.unshift([before, link]); id = before; }
  return path;
}

/** Leaves out points closer than about two metres to the line. */
function thin(line) {
  const keep = new Set([0, line.length - 1]), todo = [[0, line.length - 1]];
  while (todo.length) {
    const [first, last] = todo.pop();
    const [a, b] = [line[first], line[last]], [dx, dy] = [b[0] - a[0], b[1] - a[1]], size = dx * dx + dy * dy;
    let far = near, at;
    for (let index = first + 1; index < last; index++) {
      const share = size ? Math.max(0, Math.min(1, ((line[index][0] - a[0]) * dx + (line[index][1] - a[1]) * dy) / size)) : 0;
      const gap = Math.hypot(a[0] + share * dx - line[index][0], a[1] + share * dy - line[index][1]);
      if (gap > far) [far, at] = [gap, index];
    }
    if (at !== undefined) { keep.add(at); todo.push([first, at], [at, last]); }
  }
  return [...keep].sort((one, two) => one - two).map((index) => line[index]);
}

// The places each ride passes, in order; the streets between them come from the tiles.
const rides = {
  "landmarks": [[106.7032, 10.7766], [106.7066, 10.7757], [106.7050, 10.7868], [106.6964, 10.7832], [106.6950, 10.7825], [106.6994, 10.7797], [106.6968, 10.7770]],
  "thu-thiem": [[106.7066, 10.7760], [106.7113, 10.7786], [106.7235, 10.7710], [106.7176, 10.7875], [106.7060, 10.7868]],
  "phu-my-hung": [[106.7060, 10.7685], [106.7130, 10.7620], [106.7300, 10.7520], [106.7190, 10.7290], [106.7010, 10.7420], [106.7000, 10.7620]],
};
const out = {};
for (const [id, places] of Object.entries(rides)) {
  const ridden = new Set(), path = [];
  let here = start;
  for (const ends of [...places.map(around), new Set([start])]) for (const [from, link] of way(here, ends, ridden)) {
    here = link.to;
    const last = path.at(-1);
    // A step straight back is a spur to a stop: ride past it instead.
    if (last && last[1].to === from && last[0] === link.to) path.pop();
    else path.push([from, link]);
    ridden.add(`${Math.min(from, link.to)}:${Math.max(from, link.to)}`);
  }
  const line = thin([points[start], ...path.map(([, link]) => points[link.to])]);
  out[id] = line.map((point) => toEarth(point).map((value) => Math.round(value * 1e5) / 1e5));
  const streets = [];
  for (const [, { name, length }] of path) {
    if (streets.at(-1)?.[0] === name) streets.at(-1)[1] += length;
    else streets.push([name, length]);
  }
  console.log(id, out[id].length, "points", Math.round(path.reduce((sum, [, link]) => sum + link.length, 0)), "m");
  console.log(streets.filter(([, length]) => length > 40).map(([name, length]) => `${name || "?"} ${Math.round(length)}`).join(" | "));
}
writeFileSync(here("../src/rides.json"), `{\n${Object.entries(out).map(([id, line]) => `"${id}": ${JSON.stringify(line)}`).join(",\n")}\n}\n`);
