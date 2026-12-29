import { expect, test } from "vitest";
import type { PageWord } from "./api";
import { barsIn, barsOf, hasHidden, hasVisible, sentenceAt, TOKEN, withoutHidden, withoutVisible } from "./lib";

const line = (text: string, y: number, height = 12): PageWord[] => text.split(" ").map((w, i) => [w, i * 40, y, i * 40 + 35, y + height]);
const words = [...line("Pilot", 100, 15), ...line("The Jaipur pilot starts on 14 May.", 130), ...line("Six pharmacies agreed to", 160), ...line("take part. Each gets four.", 176)];
const pick = (i: number) => { const [a, b] = sentenceAt(words, i); return words.slice(a, b + 1).map((w) => w[0]).join(" "); };

test("a heading is its own passage", () => expect(pick(0)).toBe("Pilot"));
test("a sentence stops at its full stop", () => expect(pick(3)).toBe("The Jaipur pilot starts on 14 May."));
test("a sentence continues across printed lines", () => expect(pick(9)).toBe("Six pharmacies agreed to take part."));
test("codes are recognised in either case, and only at full length", () => {
  expect(("x GT-" + "aB".repeat(16) + ".").match(TOKEN)).toHaveLength(1);
  expect(("GT-" + "a".repeat(33)).match(TOKEN)).toBeNull();
});

const run = Array.from({ length: 43 }, (_, i) => String.fromCharCode(0xfe00 + (i % 2) * 8 + (i % 8))).join("");
test("a hidden mark is found, and survives deleting the visible code", () => {
  const line = `The${run} plan. GT-${"a".repeat(32)}`;
  expect(hasHidden(line) && hasVisible(line)).toBe(true);
  expect(hasHidden(withoutVisible(line))).toBe(true);
  expect(hasVisible(withoutVisible(line))).toBe(false);
  expect(withoutHidden(withoutVisible(line))).toBe("The plan.");
});
test("an emoji selector is not a mark", () => expect(hasHidden("\u2764\ufe0f ok")).toBe(false));

test("the drawn signature is the code itself, however it is read", () => {
  const bars = barsOf(`GT-${"0123456789abcdef".repeat(2)}`);
  const hidden = bars.map((v, i) => String.fromCharCode(0xfe00 + v + 8 * (i % 2))).join("");
  expect(bars).toHaveLength(43);
  expect(barsIn(`word${hidden}`)).toEqual(bars);
});
