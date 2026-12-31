export interface SoftBotPyPlugin {
  name: string;
  beforeCall?: (method: string, payload: Record<string, unknown>) => Promise<Record<string, unknown>> | Record<string, unknown>;
  afterCall?: (method: string, result: Record<string, unknown>) => Promise<Record<string, unknown>> | Record<string, unknown>;
}

export interface PlatformAdapter {
  name: string;
  buildPrefix(token: string, baseUrl?: string): string;
  request<T = Record<string, unknown>>(method: string, payload: Record<string, unknown>): Promise<T>;
}

const customAdapters = new Map<string, PlatformAdapter>();

/** Register a custom messenger or internal protocol adapter at runtime. */
export function registerAdapter(name: string, adapter: PlatformAdapter): void {
  customAdapters.set(name.trim().toLowerCase(), adapter);
}

export function getAdapter(name: string): PlatformAdapter | undefined {
  return customAdapters.get(name.trim().toLowerCase());
}

export async function runWithPlugins(
  method: string,
  payload: Record<string, unknown>,
  plugins: SoftBotPyPlugin[],
  dispatch: (m: string, p: Record<string, unknown>) => Promise<Record<string, unknown>>
): Promise<Record<string, unknown>> {
  let current = { ...payload };
  for (const plugin of plugins) {
    if (plugin.beforeCall) current = await plugin.beforeCall(method, current);
  }
  let result = await dispatch(method, current);
  for (let i = plugins.length - 1; i >= 0; i--) {
    const plugin = plugins[i];
    if (plugin.afterCall) result = await plugin.afterCall(method, result);
  }
  return result;
}
