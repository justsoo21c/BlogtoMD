// PostToolUse 훅: 코드·테스트 파일이 바뀌면 전체 테스트를 돌린다.
// 종료 코드 2면 stderr가 Claude에게 돌아간다. 검사를 못 돌린 경우도 2다(통과가 아니다).
import { spawn, spawnSync } from "node:child_process";
import { existsSync, readFileSync, realpathSync, statSync } from "node:fs";
import path from "node:path";

const CODE_FILE = /(\.[cm]?[jt]sx?|(^|\/)(package|tsconfig|components)\.json)$/;
const SKIPPED = /^(node_modules|\.next|\.agents|\.claude(?!\/hooks\/))\//;
// settings.json의 훅 timeout(120초)보다 짧아야 결과를 보고할 수 있다. 인자는 테스트용이다.
const TIMEOUT_MS = Number(process.argv[2] ?? 100_000);
const OUTPUT_TAIL = 4000;

function fail(message) {
  process.stderr.write(`${message}\n`);
  process.exit(2);
}

// 파일이 속한 git 작업 폴더(원본 또는 워크트리)를 찾는다.
function findCheckout(file) {
  let dir = path.dirname(file);
  while (!existsSync(path.join(dir, ".git"))) {
    const parent = path.dirname(dir);
    if (parent === dir) return undefined;
    dir = parent;
  }
  return dir;
}

// 원본과 그 워크트리는 같은 git 저장 폴더를 공유한다. 이름이 같은 다른 프로젝트와 구별한다.
function repositoryOf(checkout) {
  const dotGit = path.join(checkout, ".git");
  let store = dotGit;
  if (!statSync(dotGit).isDirectory()) {
    const gitdir = readFileSync(dotGit, "utf8").match(/^gitdir:\s*(.+?)\s*$/m)[1];
    store = path.resolve(checkout, gitdir, "../..");
  }
  const real = realpathSync.native(store);
  return process.platform === "win32" ? real.toLowerCase() : real;
}

// 셸을 거쳐 띄우므로, 멈출 때는 하위 프로세스까지 함께 끝내야 한다.
function killTree(child) {
  if (process.platform === "win32") {
    spawnSync("taskkill", ["/T", "/F", "/PID", String(child.pid)]);
  } else {
    process.kill(-child.pid, "SIGKILL");
  }
}

function runTests(cwd) {
  return new Promise((resolve) => {
    // Windows의 bun은 bun.cmd라서 셸을 거쳐야 실행된다. 명령은 고정 문자열이다.
    const child = spawn("bun run test", { cwd, shell: true, detached: process.platform !== "win32" });
    let output = "";
    const keep = (chunk) => {
      output = (output + chunk).slice(-OUTPUT_TAIL);
    };
    child.stdout.setEncoding("utf8").on("data", keep);
    child.stderr.setEncoding("utf8").on("data", keep);
    const timer = setTimeout(() => {
      killTree(child);
      fail(`테스트를 못 돌렸습니다: ${TIMEOUT_MS / 1000}초를 넘겨 중단했습니다.\n${output}`);
    }, TIMEOUT_MS);
    child.on("error", (error) => fail(`테스트를 못 돌렸습니다: ${error.message}`));
    child.on("close", (status) => {
      clearTimeout(timer);
      resolve({ status, output });
    });
  });
}

let file;
try {
  file = JSON.parse(readFileSync(0, "utf8")).tool_input.file_path;
} catch (error) {
  fail(`테스트 훅이 입력을 읽지 못했습니다: ${error.message}`);
}
if (!file) process.exit(0);

const root = process.env.CLAUDE_PROJECT_DIR ?? path.resolve(import.meta.dirname, "../..");
const target = path.resolve(root, file);
const checkout = findCheckout(target);
if (!checkout || repositoryOf(checkout) !== repositoryOf(root)) process.exit(0);

const relative = path.relative(checkout, target).replaceAll("\\", "/");
if (SKIPPED.test(relative) || !CODE_FILE.test(relative)) process.exit(0);

if (!existsSync(path.join(checkout, "node_modules"))) {
  fail(`테스트를 못 돌렸습니다. ${checkout} 에서 bun install을 먼저 실행하세요.`);
}

const { status, output } = await runTests(checkout);
if (status !== 0) fail(`테스트 실패 (${relative} 수정 후)\n${output}`);
