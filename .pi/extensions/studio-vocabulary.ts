import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

const hook = fileURLToPath(new URL("../../scripts/vocab_hook.py", import.meta.url));

export default function vocabulary(pi: ExtensionAPI) {
  pi.on("before_agent_start", (event) => {
    if (event.messageType === "custom" || !event.prompt || event.prompt.length > 8192) return;
    const result = spawnSync("python", ["-IB", hook, "--plain"], {
      input: JSON.stringify({ prompt: event.prompt }),
      encoding: "utf8",
      timeout: 5000,
      windowsHide: true,
    });
    if (result.status !== 0 || !result.stdout || event.systemPrompt.includes(result.stdout)) return;
    return { systemPrompt: event.systemPrompt + "\n\n" + result.stdout };
  });
}
