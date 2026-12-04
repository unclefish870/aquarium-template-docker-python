// The browser's own ways to signal a job's end aloud and outside the browser (block feedback): a tone through Web
// Audio, speech through the Speech API, a notification of the system. Native only (STK-04), no package. Every one may
// be missing in a browser; then it does nothing, and `supported()` says what is there. A tone and speech need the user
// to have used the page once; before that the browser keeps them silent.
import { address, PAGES } from "../api/base";

/** Hertz of the two notes of a tone: rising for a success, falling for a failure. */
const NOTES = { ok: [660, 880], failed: [440, 330] } as const;
/** Seconds a note sounds. */
const NOTE = 0.15;
const LOUDNESS = 0.2;

type AudioContextClass = typeof AudioContext;

let audio: AudioContext | null = null;

/** Web Audio's context, under its old name in older Safari. */
function audioContext(): AudioContextClass | undefined {
  const page = globalThis as {
    AudioContext?: AudioContextClass;
    webkitAudioContext?: AudioContextClass;
  };
  return page.AudioContext ?? page.webkitAudioContext;
}

/** What this browser can do of the cues. */
export function supported(): { sounds: boolean; speech: boolean; notifications: boolean } {
  return {
    sounds: audioContext() !== undefined,
    speech: "speechSynthesis" in window && typeof SpeechSynthesisUtterance !== "undefined",
    notifications: "Notification" in window,
  };
}

/** Plays the short tone of a success or a failure. */
export function chime(ok: boolean): void {
  const Context = audioContext();
  if (Context === undefined) {
    return;
  }
  const context = audio ?? new Context();
  audio = context;
  void context.resume().catch(() => undefined);
  const now = context.currentTime;
  (ok ? NOTES.ok : NOTES.failed).forEach((hertz, index) => {
    const start = now + index * NOTE;
    const tone = context.createOscillator();
    const volume = context.createGain();
    tone.type = "sine";
    tone.frequency.value = hertz;
    volume.gain.setValueAtTime(0.0001, start);
    volume.gain.exponentialRampToValueAtTime(LOUDNESS, start + 0.02);
    volume.gain.exponentialRampToValueAtTime(0.0001, start + NOTE - 0.01);
    tone.connect(volume).connect(context.destination);
    tone.start(start);
    tone.stop(start + NOTE);
  });
}

/** Says a text in the language of the interface. */
export function speak(text: string, language: string): void {
  if (!supported().speech) {
    return;
  }
  const words = new SpeechSynthesisUtterance(text);
  words.lang = language;
  window.speechSynthesis.speak(words);
}

/** Whether the system may show the program's notifications; asks the user once, on a click of theirs. */
export async function allowNotifications(): Promise<boolean> {
  if (!supported().notifications) {
    return false;
  }
  if (Notification.permission !== "default") {
    return Notification.permission === "granted";
  }
  return (await Notification.requestPermission()) === "granted";
}

/**
 * Shows a notification of the system, if allowed; a click brings the page forward and opens what it is about: `url`,
 * its address in the app, which this page opens with `open`. A browser that refuses the constructor (Chrome on Android)
 * gets it through the app's service worker, if it has one, which opens `url` in a window of the app on a click. Never
 * throws, so the other cues of a job's end still come.
 */
export function notifySystem(
  title: string,
  body: string,
  tag: string,
  url: string,
  open: () => void,
): void {
  if (!supported().notifications || Notification.permission !== "granted") {
    return;
  }
  const options = { body, tag, icon: address(PAGES.icon), data: { url } };
  try {
    const note = new Notification(title, options);
    note.onclick = () => {
      window.focus();
      open();
      note.close();
    };
  } catch {
    if ("serviceWorker" in navigator) {
      void navigator.serviceWorker
        .getRegistration()
        .then((registration) => registration?.showNotification(title, options))
        .catch(() => undefined);
    }
  }
}
