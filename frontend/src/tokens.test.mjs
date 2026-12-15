import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const stylesheet = readFileSync(new URL("./tokens.css", import.meta.url), "utf8");
const palettes = stylesheet.matchAll(/color-scheme: (light|dark);([^}]+)/g);

function luminance(hex) {
  assert.match(hex, /^#[0-9a-f]{6}$/i);
  const [red, green, blue] = hex.slice(1).match(/../g).map((pair) => {
    const channel = parseInt(pair, 16) / 255;
    return channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * red + 0.7152 * green + 0.0722 * blue;
}

const byMode = new Map(Array.from(palettes, ([, mode, css]) => [
  mode, new Map(Array.from(css.matchAll(/--([\w-]+): (#[\da-f]+);/gi), ([, name, hex]) => [name, hex])),
]));

for (const mode of ["light", "dark"]) {
  test(`${mode} palette meets text and control contrast`, (context) => {
    const palette = byMode.get(mode);
    assert.ok(palette);
    const surfaces = ["surface", "panel", "header"];
    const text = [
      ...surfaces.flatMap((background) => ["text", "muted", "inverse"].map((ink) => [ink, background])),
      ["text", "stage"],
      ["on-inverse", "inverse"],
    ];
    const controls = [
      ...surfaces.flatMap((background) => ["border", "inverse"].map((ink) => [ink, background])),
      ["inverse", "stage"],
      ["text", "panel"],
    ];

    for (const [pairs, minimum] of [[text, 4.5], [controls, 3]]) {
      let lowest = Infinity;
      for (const [foreground, background] of pairs) {
        const a = luminance(palette.get(foreground));
        const b = luminance(palette.get(background));
        const ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
        assert.ok(ratio >= minimum, `${mode} ${foreground} / ${background}: ${ratio.toFixed(2)}:1 < ${minimum}:1`);
        lowest = Math.min(lowest, ratio);
      }
      context.diagnostic(`${pairs.length} pairs at ${minimum}:1 minimum, lowest ${lowest.toFixed(2)}:1`);
    }
  });
}
