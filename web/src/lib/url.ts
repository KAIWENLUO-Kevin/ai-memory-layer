export function isSafeHttpUrl(value: unknown): value is string {
  if (
    typeof value !== "string" ||
    !/^https?:\/\/[^/\\?#\s]/i.test(value) ||
    /[\s\\]/.test(value)
  )
    return false;
  try {
    const u = new URL(value);
    return !!u.hostname && !u.username && !u.password;
  } catch {
    return false;
  }
}
