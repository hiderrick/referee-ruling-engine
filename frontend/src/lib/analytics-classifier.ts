const AUTOMATED_CLIENT =
  /bot\b|crawler|spider|slurp|headless|preview|facebookexternalhit|whatsapp|telegram|discord|twitterbot|linkedinbot|chatgpt-user|claude-user|perplexity-user|meta-externalagent|curl\/|wget\/|python-requests|go-http-client|uptimerobot|railwayhealthcheck/i;

export function isAutomatedVisitor(userAgent: string | null): boolean {
  return !userAgent?.trim() || AUTOMATED_CLIENT.test(userAgent);
}
