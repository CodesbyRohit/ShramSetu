import { mkdirSync, writeFileSync } from "node:fs";
import path from "node:path";

/** Synthetic microphone input: a tone (sound is present) and pure silence. No real voices. */
export const audioFile = (name: "tone" | "silence") => path.join(__dirname, ".audio", `${name}.wav`);

export default function makeAudio() {
  mkdirSync(path.join(__dirname, ".audio"), { recursive: true });
  const rate = 16_000;
  for (const name of ["tone", "silence"] as const) {
    const samples = rate * 5;
    const wav = Buffer.alloc(44 + samples * 2);
    wav.write("RIFF", 0); wav.writeUInt32LE(36 + samples * 2, 4); wav.write("WAVEfmt ", 8);
    wav.writeUInt32LE(16, 16); wav.writeUInt16LE(1, 20); wav.writeUInt16LE(1, 22);
    wav.writeUInt32LE(rate, 24); wav.writeUInt32LE(rate * 2, 28); wav.writeUInt16LE(2, 32); wav.writeUInt16LE(16, 34);
    wav.write("data", 36); wav.writeUInt32LE(samples * 2, 40);
    if (name === "tone") for (let i = 0; i < samples; i++) wav.writeInt16LE(Math.round(9000 * Math.sin((2 * Math.PI * 300 * i) / rate)), 44 + i * 2);
    writeFileSync(audioFile(name), wav);
  }
}
