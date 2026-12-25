import { spawnSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";

const projectRoot = fileURLToPath(new URL("../../", import.meta.url));

export function configuredValue(name: string): string {
  const fromProcess = process.env[name]?.trim();
  if (fromProcess) return fromProcess;

  const envFile = resolve(projectRoot, ".env");
  if (!existsSync(envFile)) return "";
  const line = readFileSync(envFile, "utf8")
    .split(/\r?\n/)
    .find((entry) => entry.startsWith(`${name}=`));
  if (!line) return "";
  const value = line.slice(name.length + 1).trim();
  return value.replace(/^(['"])(.*)\1$/, "$2");
}

export type LiveE2eCleanup = {
  kind: "client" | "roles";
  prefix: string;
  emails: string[];
  phones: string[];
  companyName?: string;
  companyEmail?: string;
};

export function cleanupLiveE2eData(data: LiveE2eCleanup): void {
  const result = spawnSync(
    process.env.PYTHON ?? "python",
    ["-m", "scripts.cleanup_live_e2e"],
    {
      cwd: resolve(projectRoot, "backend"),
      encoding: "utf8",
      input: JSON.stringify(data),
    },
  );
  if (result.error || result.status !== 0) {
    throw new Error(`Live browser-test cleanup failed: ${result.stderr || result.error?.message || "unknown error"}`);
  }
}
