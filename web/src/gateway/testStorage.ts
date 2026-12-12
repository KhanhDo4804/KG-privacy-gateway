// Node mới có sẵn biến toàn cục localStorage (không dùng được nếu thiếu cờ), che mất bản của jsdom.
// Test dùng một Storage trong bộ nhớ; trình duyệt thật không bị ảnh hưởng.
class MemoryStorage implements Storage {
  private data = new Map<string, string>();
  get length() { return this.data.size; }
  clear() { this.data.clear(); }
  getItem(key: string) { return this.data.has(key) ? this.data.get(key)! : null; }
  key(index: number) { return [...this.data.keys()][index] ?? null; }
  removeItem(key: string) { this.data.delete(key); }
  setItem(key: string, value: string) { this.data.set(key, String(value)); }
}

export function installMemoryStorage() {
  for (const name of ["localStorage", "sessionStorage"] as const) {
    Object.defineProperty(window, name, { value: new MemoryStorage(), configurable: true, writable: true });
  }
}
