// @vitest-environment node
// .claude/hooks/run-tests.mjs 검사. vitest.config.mts가 .claude/**를 제외하므로 여기에 둔다.
import { execFileSync, spawnSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const HOOK = path.resolve(__dirname, "../.claude/hooks/run-tests.mjs");

// git과 셸을 여러 번 띄우므로 기본 5초로는 모자랄 수 있다.
vi.setConfig({ testTimeout: 30_000 });

let base: string;

const git = (cwd: string, ...args: string[]) =>
  execFileSync("git", ["-c", "user.name=t", "-c", "user.email=t@t", ...args], { cwd, stdio: "pipe" });

type Options = { installed?: boolean; script?: string };

// 실제 테스트 대신 종료 코드와 표시 문구만 내는 가짜 프로젝트 파일을 만든다.
function fill(dir: string, exitCode: number, { installed = true, script }: Options = {}) {
  mkdirSync(path.join(dir, "lib"), { recursive: true });
  if (installed) mkdirSync(path.join(dir, "node_modules"), { recursive: true });
  writeFileSync(path.join(dir, "fake.cjs"), script ?? `console.log("FAKE-TEST-RAN"); process.exit(${exitCode});`);
  writeFileSync(path.join(dir, "package.json"), JSON.stringify({ name: "app", scripts: { test: "node fake.cjs" } }));
  return dir;
}

function makeRepo(dir: string, exitCode: number, options?: Options) {
  mkdirSync(dir, { recursive: true });
  git(dir, "init", "-q");
  git(dir, "commit", "-q", "--allow-empty", "-m", "init");
  return fill(dir, exitCode, options);
}

function runHook(root: string, input: string, ...args: string[]) {
  return spawnSync(process.execPath, [HOOK, ...args], {
    input,
    encoding: "utf8",
    env: { ...process.env, CLAUDE_PROJECT_DIR: root },
  });
}

const edit = (file: string) => JSON.stringify({ tool_name: "Edit", tool_input: { file_path: file } });

beforeEach(() => {
  base = mkdtempSync(path.join(tmpdir(), "hook-"));
});

afterEach(() => {
  rmSync(base, { recursive: true, force: true, maxRetries: 5 });
});

describe("run-tests 훅", () => {
  it("코드가 바뀌고 테스트가 통과하면 0으로 끝난다", () => {
    const root = makeRepo(path.join(base, "main"), 0);
    expect(runHook(root, edit(path.join(root, "lib/a.ts"))).status).toBe(0);
  });

  it("테스트가 실패하면 2로 끝나고 출력을 돌려준다", () => {
    const root = makeRepo(path.join(base, "main"), 1);
    const result = runHook(root, edit(path.join(root, "lib/a.ts")));
    expect(result.status).toBe(2);
    expect(result.stderr).toContain("FAKE-TEST-RAN");
  });

  it.each(["README.md", ".claude/skills/x/run.mjs", ".agents/skills/x/run.mjs", "node_modules/x/index.js"])(
    "%s 는 건너뛴다",
    (file) => {
      const root = makeRepo(path.join(base, "main"), 1);
      mkdirSync(path.dirname(path.join(root, file)), { recursive: true });
      expect(runHook(root, edit(path.join(root, file))).status).toBe(0);
    },
  );

  it("훅 스크립트 자체가 바뀌면 테스트를 돌린다", () => {
    const root = makeRepo(path.join(base, "main"), 1);
    expect(runHook(root, edit(path.join(root, ".claude/hooks/run-tests.mjs"))).status).toBe(2);
  });

  it.each([".claude/worktrees/exp", "../main-exp"])("워크트리(%s)는 그 폴더의 테스트를 돌린다", (where) => {
    const root = makeRepo(path.join(base, "main"), 0);
    const tree = path.join(root, where);
    git(root, "worktree", "add", "-q", "--detach", tree);
    fill(tree, 1);
    expect(runHook(root, edit(path.join(tree, "lib/a.ts"))).status).toBe(2);
  });

  it("워크트리의 package.json이 깨지면 통과로 치지 않는다", () => {
    const root = makeRepo(path.join(base, "main"), 0);
    const tree = path.join(base, "main-exp");
    git(root, "worktree", "add", "-q", "--detach", tree);
    fill(tree, 0);
    writeFileSync(path.join(tree, "package.json"), "<<<<<<< HEAD");
    expect(runHook(root, edit(path.join(tree, "package.json"))).status).toBe(2);
  });

  it("이름이 같아도 다른 저장소의 파일은 건너뛴다", () => {
    const root = makeRepo(path.join(base, "main"), 0);
    const other = makeRepo(path.join(base, "other"), 1);
    expect(runHook(root, edit(path.join(other, "lib/a.ts"))).status).toBe(0);
  });

  it("테스트 출력이 많아도 결과대로 끝난다", () => {
    const script = `process.stdout.write("x".repeat(3 * 1024 * 1024));`;
    const root = makeRepo(path.join(base, "main"), 0, { script });
    expect(runHook(root, edit(path.join(root, "lib/a.ts"))).status).toBe(0);
  });

  it("시간이 초과되면 2로 끝나고 테스트 프로세스도 남기지 않는다", async () => {
    const script = `setTimeout(() => require("node:fs").writeFileSync("late.txt", "x"), 4000);`;
    const root = makeRepo(path.join(base, "main"), 0, { script });
    const result = runHook(root, edit(path.join(root, "lib/a.ts")), "2000");
    expect(result.status).toBe(2);
    await sleep(5000);
    expect(existsSync(path.join(root, "late.txt"))).toBe(false);
  });

  it("부품이 설치되지 않았으면 통과로 치지 않는다", () => {
    const root = makeRepo(path.join(base, "main"), 0, { installed: false });
    const result = runHook(root, edit(path.join(root, "lib/a.ts")));
    expect(result.status).toBe(2);
    expect(result.stderr).toContain("bun install");
  });

  it("입력을 읽지 못하면 통과로 치지 않는다", () => {
    const root = makeRepo(path.join(base, "main"), 0);
    expect(runHook(root, "not json").status).toBe(2);
  });
});
