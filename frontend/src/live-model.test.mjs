import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { validateBytes } from "gltf-validator";
import { test } from "vitest";
import { modelPath, models } from "./live-model.ts";

test("every model in the map is a valid glTF binary file under 2.5 MB and 60,000 triangles", async () => {
  for (const name of Object.keys(models)) {
    const file = readFileSync(new URL(`../public${modelPath(name)}`, import.meta.url));
    assert.equal(file.toString("latin1", 0, 4), "glTF", name);
    assert.ok(file.length <= 2_500_000, `${name} is over 2.5 MB`);
    const { info, issues } = await validateBytes(new Uint8Array(file));
    assert.equal(issues.numErrors, 0, `${name}: ${issues.messages[0]?.message}`);
    assert.ok(info.totalTriangleCount <= 60_000, `${name} has ${info.totalTriangleCount} triangles`);
  }
});

test("the Draco decoder the models need is served from /draco/", () => {
  for (const file of ["draco_decoder.wasm", "draco_wasm_wrapper.js"])
    assert.ok(existsSync(new URL(`../public/draco/${file}`, import.meta.url)), file);
});
