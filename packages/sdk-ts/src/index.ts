/**
 * @prahari/sdk — TypeScript client for Prahari
 *
 * Auto-generated types from docs/openapi.yaml; hand-written client wrapper.
 *
 * @example
 * ```ts
 * import { PrahariClient } from "@prahari/sdk";
 *
 * const client = new PrahariClient({
 *   baseUrl: "https://your-prahari.example.com",
 *   token: process.env.PRAHARI_API_TOKEN,
 * });
 *
 * const alerts = await client.alerts.list({ severity: "critical" });
 * ```
 */

export { PrahariClient } from "./client.js";
export type { PrahariClientOptions } from "./client.js";
export * from "./types.js";
