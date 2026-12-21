export function detectDevice() {
  const ua = navigator.userAgent || "";
  if (/Android/i.test(ua)) {
    return "android";
  }
  const coarsePointer = window.matchMedia && window.matchMedia("(pointer: coarse)").matches;
  const narrow = window.innerWidth < 900;
  if (coarsePointer && narrow && /Mobile|Tablet/i.test(ua)) {
    return "android";
  }
  return "desktop";
}

export function supportsFullscreen() {
  return Boolean(
    detectDevice() === "desktop" &&
      document.fullscreenEnabled &&
      document.documentElement.requestFullscreen
  );
}
