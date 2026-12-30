// Stands in for the Gemini HTTP API so the real live adapter can be tested without the internet.
// The clip's outcome is chosen with GET /mode/<name>.
import { createServer } from "node:http";

let mode = "ok";
const says = (value) => ({ candidates: [{ content: { parts: [{ text: JSON.stringify(value) }] }, finishReason: "STOP" }] });
const heard = "मैं छह महीने से पेंटर हूँ, नाशिक में। मेरी उम्र तीस साल है।";
const fact = (field, value, evidence, unit = "none", skill_code = "none") => ({ field, value, unit, skill_code, evidence, certain: true });
// A confident, partly wrong model: months called years, a wrong trade code, and an age offered as experience.
const facts = [
  fact("skill", "पेंटर", "पेंटर", "none", "electrician"),
  fact("experience", "6", "छह महीने", "years"),
  fact("location", "नाशिक", "नाशिक में"),
  fact("name", "रमेश", "मेरा नाम रमेश है"),
];

createServer((request, response) => {
  if (request.url.startsWith("/mode/")) { mode = request.url.slice(6); return response.end(mode); }
  let body = "";
  request.on("data", (d) => (body += d));
  request.on("end", () => {
    const status = { down: 503, quota: 429, refused: 400 }[mode] ?? 200;
    const wantsFacts = body.includes("skill_code");
    let answer = wantsFacts ? says({ facts }) : says({ speech_detected: true, transcript: heard });
    if (mode === "nospeech") answer = says({ speech_detected: false, transcript: "" });
    if (mode === "garbage") answer = { candidates: [] };
    response.writeHead(status, { "content-type": "application/json" });
    response.end(JSON.stringify(status === 200 ? answer : { error: { message: "stub" } }));
  });
}).listen(8199, "127.0.0.1");
