import { describe, expect, it } from "vitest";
import { isAutomatedVisitor } from "./analytics-classifier";

describe("automated analytics visitor detection", () => {
  it.each([
    "Mozilla/5.0 (compatible; GPTBot/1.2)",
    "ClaudeBot/1.0",
    "Perplexity-User/1.0",
    "Googlebot/2.1",
    "curl/8.0",
  ])("recognizes automated client %s", (userAgent) => {
    expect(isAutomatedVisitor(userAgent)).toBe(true);
  });

  it("classifies a normal browser as human", () => {
    expect(
      isAutomatedVisitor(
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/140.0 Safari/537.36",
      ),
    ).toBe(false);
  });

  it("does not count missing user agents as humans", () => {
    expect(isAutomatedVisitor(null)).toBe(true);
  });
});
