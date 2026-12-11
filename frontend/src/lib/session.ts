/** This tab's isolated world: a random id kept in sessionStorage (a refresh keeps the same town). */
const KEY = "echoverse:session";
let cached: string | null = null;

function randomId(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) return crypto.randomUUID();
  return Array.from({ length: 4 }, () => Math.random().toString(36).slice(2, 10)).join("");
}

export function sessionId(): string {
  if (cached) return cached;
  if (typeof window === "undefined") return "default";
  try {
    cached = sessionStorage.getItem(KEY);
    if (!cached || !/^[A-Za-z0-9_-]{1,64}$/.test(cached)) {
      cached = randomId();
      sessionStorage.setItem(KEY, cached);
    }
  } catch {
    cached ??= randomId(); // storage blocked: a fresh world per page load
  }
  return cached;
}
