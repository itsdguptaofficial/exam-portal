import { formatDuration } from "../core/ui.js";

export class ExamTimer {
  constructor(element, { initialSeconds = 0, onExpire = null } = {}) {
    this.element = element;
    this.remainingSeconds = Math.max(0, Math.floor(initialSeconds));
    this.onExpire = onExpire;
    this._intervalId = null;
    this._expiredFired = false;
    this.render();
  }

  start() {
    this.stop();
    this._intervalId = window.setInterval(() => {
      if (this.remainingSeconds > 0) {
        this.remainingSeconds -= 1;
        this.render();
      }
      if (this.remainingSeconds <= 0 && !this._expiredFired) {
        this._expiredFired = true;
        this.stop();
        this.onExpire?.();
      }
    }, 1000);
  }

  sync(serverRemainingSeconds) {
    this.remainingSeconds = Math.max(0, Math.floor(serverRemainingSeconds));
    this.render();
    if (this.remainingSeconds <= 0 && !this._expiredFired) {
      this._expiredFired = true;
      this.stop();
      this.onExpire?.();
    }
  }

  render() {
    if (!this.element) return;
    this.element.textContent = formatDuration(this.remainingSeconds);
    this.element.classList.toggle("timer-critical", this.remainingSeconds <= 300);
  }

  stop() {
    if (this._intervalId !== null) {
      window.clearInterval(this._intervalId);
      this._intervalId = null;
    }
  }
}
