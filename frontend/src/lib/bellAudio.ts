// Minimal Web Audio synth bell so the monitor page can ring without shipping
// audio files. Patterns mirror the backend BellPattern enum.

let ctx: AudioContext | null = null;
let continuousTimer: ReturnType<typeof setInterval> | null = null;

function getCtx(): AudioContext {
  if (!ctx) ctx = new (window.AudioContext || (window as any).webkitAudioContext)();
  return ctx;
}

function tone(freq: number, start: number, duration: number, gain = 0.25) {
  const ac = getCtx();
  const osc = ac.createOscillator();
  const g = ac.createGain();
  osc.type = "sine";
  osc.frequency.value = freq;
  g.gain.setValueAtTime(0, ac.currentTime + start);
  g.gain.linearRampToValueAtTime(gain, ac.currentTime + start + 0.02);
  g.gain.exponentialRampToValueAtTime(0.0001, ac.currentTime + start + duration);
  osc.connect(g).connect(ac.destination);
  osc.start(ac.currentTime + start);
  osc.stop(ac.currentTime + start + duration + 0.05);
}

export function stopBell() {
  if (continuousTimer) {
    clearInterval(continuousTimer);
    continuousTimer = null;
  }
}

/** Ring a pattern. Returns immediately; audio schedules on the audio clock. */
export function ringBell(pattern: string) {
  stopBell();
  try {
    getCtx().resume?.();
  } catch {
    /* ignore */
  }
  const p = (pattern || "SINGLE").toUpperCase();
  switch (p) {
    case "DOUBLE":
      tone(880, 0, 0.4);
      tone(880, 0.5, 0.4);
      break;
    case "LONG":
      tone(660, 0, 1.6, 0.3);
      break;
    case "MELODY":
      [660, 784, 988, 784, 1046].forEach((f, i) => tone(f, i * 0.28, 0.32));
      break;
    case "CONTINUOUS": {
      const beat = () => {
        tone(988, 0, 0.25, 0.35);
        tone(740, 0.3, 0.25, 0.35);
      };
      beat();
      continuousTimer = setInterval(beat, 900);
      break;
    }
    case "SINGLE":
    default:
      tone(880, 0, 0.6);
      break;
  }
}
