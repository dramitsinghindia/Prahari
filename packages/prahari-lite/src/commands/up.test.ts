import { describe, expect, it } from "vitest";

import { isSafeRef } from "./up.js";

const at = (ref: string) => new URL(`https://raw.githubusercontent.com/dramitsinghindia/Prahari/${ref}/f.yml`).pathname;

describe("isSafeRef", () => {
  it.each(["main", "v24.5.0", "release/24.5", "feature/a.b_c-d", "0123abc"])("accepts %s", (ref) => {
    expect(isSafeRef(ref)).toBe(true);
    expect(at(ref)).toBe(`/dramitsinghindia/Prahari/${ref}/f.yml`);
  });

  it("refuses a ref that climbs into another repository", () => {
    const ref = "../../someone/else/main";
    expect(at(ref)).toBe("/someone/else/main/f.yml");
    expect(isSafeRef(ref)).toBe(false);
  });

  it.each(["", "..", "a/../b", "./main", "/main", "a b", "main?x=1", "main#x", "a%2e%2e/b"])("refuses %j", (ref) => {
    expect(isSafeRef(ref)).toBe(false);
  });
});
