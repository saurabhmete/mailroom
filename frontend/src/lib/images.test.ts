import { shrinkImage, targetSize } from "./images";

describe("targetSize", () => {
  it("scales the longer side down to the limit and keeps the proportions", () => {
    expect(targetSize(4000, 3000, 2400)).toEqual({ width: 2400, height: 1800 });
    expect(targetSize(3000, 4000, 2400)).toEqual({ width: 1800, height: 2400 });
  });
  it("never scales up", () => {
    expect(targetSize(800, 600, 2400)).toEqual({ width: 800, height: 600 });
  });
  it("never produces a zero side", () => {
    expect(targetSize(10000, 1, 2400).height).toBe(1);
  });
});

describe("shrinkImage", () => {
  it("returns small JPEGs untouched instead of compressing them twice", async () => {
    const small = new File([new Uint8Array(1000)], "p.jpg", { type: "image/jpeg" });
    expect(await shrinkImage(small)).toBe(small);
  });

  it("explains an undecodable photo in plain words", async () => {
    vi.stubGlobal("createImageBitmap", () => Promise.reject(new Error("bad")));
    const heic = new File([new Uint8Array(2_000_000)], "IMG_1.heic", { type: "image/heic" });
    await expect(shrinkImage(heic)).rejects.toThrow('Could not read "IMG_1.heic"');
  });
});
