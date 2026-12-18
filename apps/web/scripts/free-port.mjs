// Frees the dev server port before `npm run dev` (run automatically as the `predev` script).
// Port: first CLI argument, else $PORT, else 3410. Works on macOS, Linux and Windows.
import { execSync } from "node:child_process";

const port = Number(process.argv[2] ?? process.env.PORT ?? 3410);
if (!Number.isInteger(port) || port <= 0) {
  console.error(`free-port: invalid port "${process.argv[2] ?? process.env.PORT}"`);
  process.exit(1);
}

function pidsOnPort() {
  try {
    if (process.platform === "win32") {
      const out = execSync(`netstat -ano -p tcp`, { encoding: "utf8" });
      return [
        ...new Set(
          out
            .split(/\r?\n/)
            .filter((l) => /LISTENING/i.test(l) && new RegExp(`:${port}\\s`).test(l))
            .map((l) => l.trim().split(/\s+/).pop()),
        ),
      ].filter((pid) => pid && pid !== "0");
    }
    const out = execSync(`lsof -nP -ti tcp:${port} -sTCP:LISTEN`, { encoding: "utf8" });
    return [...new Set(out.split(/\s+/).filter(Boolean))];
  } catch {
    return []; // lsof exits 1 when nothing is listening
  }
}

const pids = pidsOnPort().filter((pid) => Number(pid) !== process.pid);
if (pids.length === 0) process.exit(0);

for (const pid of pids) {
  try {
    if (process.platform === "win32") execSync(`taskkill /PID ${pid} /T /F`, { stdio: "ignore" });
    else process.kill(Number(pid), "SIGKILL");
    console.log(`free-port: stopped process ${pid} on port ${port}`);
  } catch (err) {
    console.warn(`free-port: could not stop process ${pid} on port ${port}: ${err.message}`);
  }
}
