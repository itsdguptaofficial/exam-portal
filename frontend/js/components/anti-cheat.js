export class AntiCheatMonitor {
  constructor({ deviceType, onViolation, onFullscreenExit } = {}) {
    this.deviceType = deviceType || "desktop";
    this.onViolation = onViolation;
    this.onFullscreenExit = onFullscreenExit;
    this._active = false;
    this._lastEventTime = new Map();
    this._listeners = [];
  }

  report(eventType, metadata = {}) {
    if (!this._active) return;
    const now = Date.now();
    const last = this._lastEventTime.get(eventType) || 0;
    if (now - last < 1500) return; // 1.5s debounce prevents burst duplicates
    this._lastEventTime.set(eventType, now);
    this.onViolation?.(eventType, { device: this.deviceType, ...metadata });
  }

  _bind(target, eventName, handler, options) {
    target.addEventListener(eventName, handler, options);
    this._listeners.push(() => target.removeEventListener(eventName, handler, options));
  }

  start() {
    if (this._active) return;
    this._active = true;

    // Cross-platform: tab or app switching
    this._bind(document, "visibilitychange", () => {
      if (document.visibilityState === "hidden") {
        this.report("tab_switch", { visibility: "hidden" });
      }
    });

    // Cross-platform: clipboard & context menu blockers
    this._bind(document, "paste", (e) => {
      e.preventDefault();
      this.report("paste_attempt", { source: "document" });
    }, true);

    this._bind(document, "copy", (e) => {
      e.preventDefault();
      this.report("copy_attempt", { source: "document" });
    }, true);

    this._bind(document, "cut", (e) => {
      e.preventDefault();
      this.report("copy_attempt", { source: "document_cut" });
    }, true);

    this._bind(document, "contextmenu", (e) => {
      e.preventDefault();
      this.report("context_menu", { source: "document" });
    }, true);

    // Desktop-only rules (prevents Android soft-keyboard / notification false positives)
    if (this.deviceType === "desktop") {
      this._bind(window, "blur", () => {
        this.report("window_blur", { reason: "window_blur" });
      });

      this._bind(document, "fullscreenchange", () => {
        if (!document.fullscreenElement) {
          this.report("fullscreen_exit", { reason: "fullscreen_exited" });
          this.onFullscreenExit?.();
        }
      });

      this._bind(document, "keydown", (e) => {
        const key = (e.key || "").toLowerCase();
        const mod = e.ctrlKey || e.metaKey;
        const isDevtools =
          e.key === "F12" ||
          (mod && e.shiftKey && (key === "i" || key === "j" || key === "c")) ||
          (mod && key === "u");
        if (isDevtools) {
          e.preventDefault();
          this.report("devtools_shortcut", { key: e.key });
        }
      }, true);
    }
  }

  stop() {
    this._active = false;
    for (const unbind of this._listeners) {
      unbind();
    }
    this._listeners = [];
  }
}
