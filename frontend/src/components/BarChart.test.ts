import { barGeometry } from "./BarChart";

it("makes taller values taller and keeps bars inside the drawing", () => {
  const g = barGeometry([{ label: "2023", value: 100 }, { label: "2024", value: 200 }]);
  expect(g.bars[1]!.height).toBeCloseTo(g.bars[0]!.height * 2);
  expect(g.bars.every((b) => b.x >= 0 && b.x + b.width <= 320)).toBe(true);
  expect(g.bars.every((b) => b.y >= 0 && b.y + b.height <= 180)).toBe(true);
  expect(g.bars[0]!.y + g.bars[0]!.height).toBeCloseTo(g.zeroY); // positive bars stand on the zero line
});

it("hangs money-back bars below the zero line", () => {
  const g = barGeometry([{ label: "a", value: 100 }, { label: "b", value: -50 }]);
  expect(g.bars[1]!.y).toBeCloseTo(g.zeroY);
  expect(g.bars[1]!.height).toBeGreaterThan(0);
  expect(g.zeroY).toBeLessThan(180 - 24);
});

it("copes with no bars, one bar and all zeros", () => {
  expect(barGeometry([]).bars).toEqual([]);
  expect(barGeometry([{ label: "x", value: 0 }]).bars[0]!.height).toBe(0);
  const one = barGeometry([{ label: "x", value: 5 }]).bars[0]!;
  expect(one.width).toBeLessThanOrEqual(56);
});
