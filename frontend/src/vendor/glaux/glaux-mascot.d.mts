/** GlauxMascot 1.3 — linh vật cú của GlauxFlow (SVG + JavaScript thuần) */

export type GlauxExpression =
  | 'idle' | 'happy' | 'love' | 'wow' | 'sleepy' | 'think' | 'error' | 'dizzy'
  | 'angry' | 'wink' | 'star' | 'loading' | 'success' | 'cry' | 'meh' | 'focus'
  | 'warning' | 'shy';

/** 5 trạng thái ứng dụng */
export type GlauxAppState = 'idle' | 'thinking' | 'working' | 'review' | 'done';

/** Trạng thái AI Agent (ánh xạ sẵn sang biểu cảm) */
export type GlauxAgentState =
  | 'greeting' | 'positive_feedback' | 'unexpected_result' | 'inactive' | 'planning'
  | 'failed' | 'overloaded' | 'forbidden' | 'tip' | 'insight' | 'waiting' | 'apology'
  | 'low_confidence' | 'tool_call'
  | 'case_opened' | 'retrieval' | 'rule_check' | 'rule_block' | 'evidence_found'
  | 'approval_pending' | 'limit_exceeded' | 'payment_success' | 'system_error'
  | 'insufficient_evidence';

export type GlauxAction = 'hop' | 'jump' | 'spin' | 'squish' | 'nod' | 'dance' | 'sleep' | 'wave' | 'headshake' | 'shake';

export interface GlauxOptions {
  /** Biểu cảm khi khởi tạo. Mặc định 'idle' */
  expression?: GlauxExpression;
  /** Mắt và mặt quay theo con trỏ. Mặc định true */
  follow?: boolean;
  /** Chớp mắt ngẫu nhiên 2–4 giây. Mặc định true */
  blink?: boolean;
  /** false = vẽ một khung tĩnh, không chạy vòng lặp (dùng cho icon, danh sách). Mặc định true */
  animate?: boolean;
  /** Cho bấm vào mascot và theo dõi con trỏ. Mặc định true */
  interactive?: boolean;
  /** 'full' = toàn thân, 'face' = cắt cận mặt (avatar). Mặc định 'full' */
  framing?: 'full' | 'face';
  /** Hiện ăng-ten phát sáng. Mặc định false (giữ đúng hình mẫu) */
  antenna?: boolean;
  /** 'dark' thay bóng đổ bằng quầng sáng cho nền tối. Mặc định 'light' */
  theme?: 'light' | 'dark';
  /** Nhãn cho trình đọc màn hình */
  label?: string;
  onPoke?: (glaux: GlauxInstance) => void;
  onChange?: (expression: GlauxExpression, glaux: GlauxInstance) => void;
}

export interface GlauxInstance {
  readonly key: GlauxExpression;
  setState(state: GlauxAppState | GlauxAgentState | GlauxExpression): GlauxInstance;
  setAgentState(state: GlauxAgentState | GlauxAppState | GlauxExpression): GlauxInstance;
  setExpression(expression: GlauxExpression): GlauxInstance;
  play(action: GlauxAction): GlauxInstance;
  say(text: string, ms?: number): GlauxInstance;
  set<K extends 'follow' | 'blink' | 'antenna' | 'theme'>(name: K, value: GlauxOptions[K]): GlauxInstance;
  destroy(): void;
}

export interface GlauxMascotStatic {
  version: string;
  create(el: HTMLElement, opts?: GlauxOptions): GlauxInstance;
  expressions: { key: GlauxExpression; label: string; use: string }[];
  /** 16 biểu cảm chính (không gồm 'warning') */
  core: GlauxExpression[];
  states: { state: GlauxAppState; expression: GlauxExpression }[];
  agentStates: { state: string; expression: GlauxExpression }[];
  actions: GlauxAction[];
  easing: Record<string, (u: number, ...a: number[]) => number>;
}

declare const GlauxMascot: GlauxMascotStatic;
export default GlauxMascot;
export { GlauxMascot };

declare global {
  interface Window { GlauxMascot: GlauxMascotStatic }
}
