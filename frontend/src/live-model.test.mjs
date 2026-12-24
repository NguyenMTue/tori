import assert from "node:assert/strict";
import { existsSync, openSync, readSync, statSync } from "node:fs";
import { test } from "vitest";
import { modelPath, models } from "./live-model.ts";

test("every model in the map is a glTF binary file under 2.5 MB", () => {
  for (const name of Object.keys(models)) {
    const file = new URL(`../public${modelPath(name)}`, import.meta.url);
    const header = Buffer.alloc(4);
    readSync(openSync(file, "r"), header, 0, 4, 0);
    assert.equal(header.toString("latin1"), "glTF", name);
    assert.ok(statSync(file).size <= 2_500_000, `${name} is over 2.5 MB`);
  }
});

test("the Draco decoder the models need is served from /draco/", () => {
  for (const file of ["draco_decoder.wasm", "draco_wasm_wrapper.js"])
    assert.ok(existsSync(new URL(`../public/draco/${file}`, import.meta.url)), file);
});
