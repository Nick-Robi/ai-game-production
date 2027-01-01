import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import type { Plugin } from "@opencode-ai/plugin";

const hook = fileURLToPath(new URL("../../scripts/vocab_hook.py", import.meta.url));

export const vocabulary: Plugin = async () => ({
  "chat.message": async (_, { message, parts }) => {
    const prompt = parts.flatMap(p => p.type === "text" && !p.synthetic && !p.ignored ? [p.text] : []).join("\n");
    if (!prompt || prompt.length > 8192) return;
    const result = spawnSync("python", ["-IB", hook, "--plain"], {
      input: JSON.stringify({ prompt }),
      encoding: "utf8",
      timeout: 5000,
      windowsHide: true,
    });
    if (result.status !== 0 || !result.stdout || message.system?.includes(result.stdout)) return;
    message.system = [message.system, result.stdout].filter(Boolean).join("\n\n");
  },
});
