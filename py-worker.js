// 앱 모드: 브라우저 안 Python(Pyodide)으로 backend의 계산 코드를 그대로 실행하는 작업자(Web Worker).
// 화면(api.ts)이 {id, name, body}를 보내면 browser_engine.call(name, body)의 결과를 돌려준다.
// Pyodide 314부터는 모듈 방식 작업자만 지원하므로 api.ts에서 { type: "module" }로 만든다.
import { loadPyodide } from "./pyodide/pyodide.mjs";

const PACKAGES = ["numpy", "pandas", "shapely", "pydantic"];
const say = (text) => postMessage({ type: "progress", text });

const ready = (async () => {
  say("Python 준비 중…");
  const py = await loadPyodide({ indexURL: new URL("pyodide/", self.location.href).href });
  say("계산 패키지(numpy·pandas·shapely) 준비 중…");
  await py.loadPackage(PACKAGES, { messageCallback: () => {} });
  say("계산 코드·낙뢰 데이터 불러오는 중…");
  const manifest = await (await fetch("py/manifest.json")).json();
  py.FS.mkdirTree("/app/backend");
  py.FS.mkdirTree("/app/data");
  for (const f of manifest.files) {
    const buf = new Uint8Array(await (await fetch("py/" + f)).arrayBuffer());
    py.FS.writeFile("/app/" + f, buf);
  }
  py.runPython("import sys; sys.path.insert(0, '/app/backend'); import browser_engine");
  postMessage({ type: "ready" });
  return py.globals.get("browser_engine").call;
})();

ready.catch((e) => postMessage({ type: "failed", text: String(e && e.message ? e.message : e) }));

onmessage = async (ev) => {
  const { id, name, body } = ev.data;
  try {
    const call = await ready;
    postMessage({ type: "result", id, json: call(name, JSON.stringify(body ?? null)) });
  } catch (e) {
    postMessage({ type: "result", id, json: JSON.stringify({ ok: false, status: 500, detail: "계산 엔진 오류: " + String(e && e.message ? e.message : e) }) });
  }
};
