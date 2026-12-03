// Types for microapps-sdk.js. Spec: docs/spec.md

export const SDK_VERSION: string;

export type ErrorCode =
  | "not_allowed"
  | "bad_request"
  | "ha_error"
  | "unavailable"
  | "unknown_type"
  | "timeout"
  | "no_host";

export class MicroAppError extends Error {
  code: ErrorCode;
}

export interface HassState {
  entity_id: string;
  state: string;
  attributes: Record<string, unknown>;
  last_changed: string;
}

export interface Theme {
  scheme: "light" | "dark";
  colors: { ground: string; card: string; ink: string; muted: string; accent: string; accent_tint: string; line: string };
  radius: number;
  radius_small: number;
  font: string;
}

export interface Context {
  form: "tablet" | "phone";
  insets: { top: number; right: number; bottom: number; left: number };
  locale: string;
}

export interface ServiceTarget {
  entity_id?: string | string[];
}

export interface MicroApp {
  host: { name: string; version: string; platform: "web" | "ios" };
  app: { id: string; version: string };
  context: Context;
  theme: Theme;
  connected: boolean;
  getStates(entityIds?: string[]): Promise<HassState[]>;
  callService(
    domain: string,
    service: string,
    data?: Record<string, unknown>,
    target?: ServiceTarget,
    opts?: { returnResponse?: boolean },
  ): Promise<unknown>;
  subscribeEntities(
    entityIds: string[],
    callback: (states: Record<string, HassState>, changed: Record<string, HassState | null>) => void,
  ): () => void;
  ws<T = unknown>(message: { type: string; [key: string]: unknown }): Promise<T>;
  storage: { get<T = unknown>(key: string): Promise<T | null>; set(key: string, value: unknown): Promise<null> };
  haptic(style?: "light" | "medium" | "success" | "warning"): Promise<null>;
  close(): Promise<null>;
  on(event: "theme", callback: (theme: Theme) => void): () => void;
  on(event: "connection", callback: (connected: boolean) => void): () => void;
}

export function connect(options?: {
  timeout?: number;
  window?: Window;
  applyTheme?: boolean;
  onError?: (error: MicroAppError) => void;
}): Promise<MicroApp>;

export function applyTheme(theme: Theme, context: Context | null, root: HTMLElement): void;
