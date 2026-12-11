import assert from "node:assert/strict";
import test from "node:test";
import { isIT } from "./isIT.js";

test("hanya description IT yang melihat antrian masukan", () => {
  assert.equal(isIT({ description: "IT" }), true);
  assert.equal(isIT({ description: "sales" }), false);
  assert.equal(isIT(null), false);
});
