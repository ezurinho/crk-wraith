"""FastAPI app: JSON API, MJPEG screen stream and the static dashboard."""
from __future__ import annotations

import io
import json
import time
import zipfile
from datetime import datetime
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

import cv2
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from pydantic import BaseModel

from . import __version__, app_settings
from .adb import AdbError, detect_adb
from .changelog import update_info
from .report import (breakdown_history, build_diagnostics, build_report, compare_latest_runs, compare_latest_vs_average,
                     render_history_csv, render_history_markdown, render_markdown, summarize_history, filter_history,
)
from .report_html import render_html
from .state import AppState, StateError

WEB_DIR = Path(__file__).resolve().parent.parent / "web"
BOUNDARY = "crkframe"
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1", "testserver"})
CSP = ("default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
       "script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
MUTATING_METHODS = frozenset({"POST", "PUT", "DELETE", "PATCH"})


def is_loopback_host(host: str) -> bool:
    """True when a bind address only listens on this machine."""
    text = str(host or "").strip().lower()
    if text.startswith("[") and text.endswith("]"):
        text = text[1:-1]
    return text in {"127.0.0.1", "localhost", "::1"} or text.startswith("127.")


def _host_name(host_header: str) -> str:
    """Hostname part of a Host header ('127.0.0.1:8791' -> '127.0.0.1', '[::1]:8791' -> '::1')."""
    text = str(host_header or "").strip().lower()
    if text.startswith("["):
        end = text.find("]")
        return text[1:end] if end != -1 else text
    if text.count(":") > 1:
        return text
    return text.rsplit(":", 1)[0] if ":" in text else text


class ConnectBody(BaseModel):
    adb_path: str | None = None
    port: int | None = None


class StartBody(BaseModel):
    dry: bool = False


class MumuLaunchBody(BaseModel):
    index: int = 0


class MumuCpuBody(BaseModel):
    index: int = 0
    keys: list[str] = []


class MumuCapBody(BaseModel):
    index: int = 0
    percent: int = 100


class MumuWindowBody(BaseModel):
    index: int = 0
    action: str = "hide"


class MumuWindowsBody(BaseModel):
    action: str = "hide"


class MumuAppBody(BaseModel):
    index: int = 0
    action: str = "launch"


class MumuToolBody(BaseModel):
    index: int = 0
    name: str = "top_most"


class MumuRenameBody(BaseModel):
    index: int = 0
    name: str = ""


class MumuSettingBody(BaseModel):
    index: int = 0
    key: str = ""
    value: str = ""


class StayOnBody(BaseModel):
    on: bool = True


class TemplateBody(BaseModel):
    name: str
    png: str


class TemplateRenameBody(BaseModel):
    old: str
    new: str


class PauseBody(BaseModel):
    paused: bool = True


class FinishBody(BaseModel):
    on: bool = True


class TapBody(BaseModel):
    x: int
    y: int
    hold_ms: int = 0


class SwipeBody(BaseModel):
    x1: int
    y1: int
    x2: int
    y2: int
    ms: int = 300


class KeyBody(BaseModel):
    key: str = "back"


class MacroBody(BaseModel):
    name: str
    steps: list[dict]


class MacroPlayBody(BaseModel):
    loops: int = 1
    speed: float = 1.0


class WebhookTestBody(BaseModel):
    url: str = ""


class AnnotateRunBody(BaseModel):
    started_at: float
    ended_at: float
    tag: str = ""
    note: str = ""


class RunKeyBody(BaseModel):
    started_at: float
    ended_at: float


class AutostartBody(BaseModel):
    enabled: bool


class AppSettingsBody(BaseModel):
    close_to_tray: bool | None = None
    notify_run_end: bool | None = None
    notify_sound: bool | None = None
    hotkeys: bool | None = None
    on_top: bool | None = None
    connect_on_start: bool | None = None
    skipped_version: str | None = None


def encode_jpeg(frame, quality: int = 72) -> bytes:
    ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    if not ok:
        raise HTTPException(status_code=500, detail="JPEG encode failed")
    return buf.tobytes()


def create_app(state: AppState, host: str = "127.0.0.1") -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        state.scheduler_start()
        try:
            yield
        finally:
            state.shutdown()

    app = FastAPI(
        title="CRK Wraith",
        version=__version__,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    loopback_only = is_loopback_host(host)
    allowed_hosts = set(LOOPBACK_HOSTS)
    if loopback_only:
        allowed_hosts.add(_host_name(host))

    @app.middleware("http")
    async def guard(request: Request, call_next):
        headers = request.headers
        if loopback_only:
            host_name = _host_name(headers.get("host") or "")
            if host_name and host_name not in allowed_hosts:
                return JSONResponse(status_code=403, content={"detail": "host not allowed"})
        if request.method in MUTATING_METHODS:
            origin = headers.get("origin")
            if origin is not None:
                parts = urlsplit(origin)
                if parts.scheme not in {"http", "https"} or parts.netloc.lower() != (headers.get("host") or "").lower():
                    return JSONResponse(status_code=403, content={"detail": "cross-origin request refused"})
        response = await call_next(request)
        if request.url.path == "/" or request.url.path.startswith("/assets/"):
            response.headers.setdefault("Content-Security-Policy", CSP)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        return response

    # -- dashboard -----------------------------------------------------
    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(WEB_DIR / "index.html", media_type="text/html; charset=utf-8")

    @app.get("/assets/{asset}")
    def asset(asset: str) -> FileResponse:
        path = (WEB_DIR / asset).resolve()
        if path.parent != WEB_DIR.resolve() or not path.is_file():
            raise HTTPException(status_code=404, detail="no such asset")
        return FileResponse(path)

    # -- state ---------------------------------------------------------
    @app.get("/api/state")
    def api_state() -> Response:
        return JSONResponse(content=state.snapshot(), headers={"Cache-Control": "no-store"})

    @app.get("/api/app")
    def api_app() -> Response:
        """Desktop app info: version, mode, data folder, window memory and autostart."""
        return JSONResponse(content=state.app_info(), headers={"Cache-Control": "no-store"})

    @app.post("/api/app/autostart")
    def api_app_autostart(body: AutostartBody) -> Response:
        """Turn start with Windows on or off (HKCU Run value, no admin rights)."""
        try:
            info = state.set_autostart(body.enabled)
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return JSONResponse(content=info, headers={"Cache-Control": "no-store"})

    @app.post("/api/app/settings")
    def api_app_settings(body: AppSettingsBody) -> Response:
        """Save the desktop app settings: close to tray, run end notify, hotkeys and always on top."""
        patch = {key: value for key, value in body.model_dump().items() if value is not None}
        try:
            info = state.set_app_settings(patch)
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return JSONResponse(content=info, headers={"Cache-Control": "no-store"})

    @app.post("/api/app/open-folder")
    def api_app_open_folder() -> dict:
        """Open the data folder in File Explorer (desktop app only)."""
        try:
            return state.open_data_folder()
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/adb")
    def api_adb() -> dict:
        found = detect_adb()
        return {"adb_path": found, "found": bool(found)}

    @app.get("/api/update")
    def api_update(check: bool = Query(default=False)) -> dict:
        info = update_info(check=bool(check), use_cache=True)
        settings = getattr(state, "app_settings", None) or {}
        skipped = str(settings.get("skipped_version") or "")
        info["skipped_version"] = skipped
        info["skipped"] = bool(skipped and info.get("latest") and skipped == str(info.get("latest")))
        updater = getattr(state, "updater", None)
        if updater is not None:
            info["updater"] = updater.status_dict()
        return info

    @app.post("/api/update/apply")
    def api_update_apply() -> dict:
        """Start the auto-update in the background: check, download, verify, install and restart."""
        updater = getattr(state, "updater", None)
        if updater is None:
            return {"ok": False, "state": "error", "error": "auto-update is not ready", "message": ""}
        return updater.apply()

    # -- device --------------------------------------------------------
    @app.post("/api/device/connect")
    def api_connect(body: ConnectBody) -> dict:
        try:
            return state.connect(body.adb_path, body.port)
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/device/tap")
    def api_device_tap(body: TapBody) -> dict:
        """One manual tap on the device from the dashboard; refused while the engine is running."""
        try:
            return state.device_tap(body.x, body.y, body.hold_ms)
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except AdbError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.post("/api/device/swipe")
    def api_device_swipe(body: SwipeBody) -> dict:
        """One manual swipe (drag) on the device; refused while the engine is running."""
        try:
            return state.device_swipe(body.x1, body.y1, body.x2, body.y2, body.ms)
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except AdbError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.post("/api/device/launch")
    def api_launch() -> dict:
        """Open Cookie Run: Kingdom on the emulator (launcher intent over adb)."""
        try:
            return state.device_launch_game()
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except AdbError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.post("/api/device/restart")
    def api_device_restart() -> dict:
        """Close Cookie Run: Kingdom and open it again (force-stop + launcher intent)."""
        try:
            return state.device_restart_game()
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except AdbError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.post("/api/device/key")
    def api_device_key(body: KeyBody) -> dict:
        """Send one Android navigation key (back or home); refused while the engine is running."""
        try:
            return state.device_key(body.key)
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except AdbError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.post("/api/device/wake")
    def api_device_wake() -> dict:
        """Wake the emulator screen and dismiss a lock screen that has no PIN."""
        try:
            return state.device_wake()
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except AdbError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.post("/api/device/stayon")
    def api_device_stayon(body: StayOnBody) -> dict:
        """Keep the emulator screen on while plugged in (`svc power stayon`)."""
        try:
            return state.device_stay_on(body.on)
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except AdbError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.get("/api/frame")
    def api_frame() -> Response:
        try:
            frame = state.frame()
        except StateError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except AdbError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return Response(content=encode_jpeg(frame), media_type="image/jpeg",
                        headers={"Cache-Control": "no-store"})

    @app.get("/api/stream")
    def api_stream() -> StreamingResponse:
        def frames():
            try:
                while True:
                    try:
                        blob = encode_jpeg(state.stream_frame(), quality=70)
                    except (StateError, AdbError):
                        time.sleep(0.4)
                        continue
                    yield (f"--{BOUNDARY}\r\nContent-Type: image/jpeg\r\n"
                           f"Content-Length: {len(blob)}\r\n\r\n").encode() + blob + b"\r\n"
                    time.sleep(0.08)
            except GeneratorExit:
                return

        return StreamingResponse(
            frames(),
            media_type=f"multipart/x-mixed-replace; boundary={BOUNDARY}",
            headers={"Cache-Control": "no-store"},
        )

    # -- mumu instances ------------------------------------------------
    @app.get("/api/mumu/instances")
    def api_mumu_instances() -> dict:
        return state.mumu_instances()

    @app.get("/api/mumu/settings")
    def api_mumu_settings(index: int = 0) -> dict:
        try:
            return state.mumu_settings(index)
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/mumu/launch")
    def api_mumu_launch(body: MumuLaunchBody) -> dict:
        try:
            return state.mumu_launch(body.index)
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/mumu/start-all")
    def api_mumu_start_all() -> dict:
        try:
            return state.mumu_start_all()
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/mumu/restart")
    def api_mumu_restart(body: MumuLaunchBody) -> dict:
        try:
            return state.mumu_restart(body.index)
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/mumu/shutdown")
    def api_mumu_shutdown(body: MumuLaunchBody) -> dict:
        try:
            return state.mumu_shutdown(body.index)
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/mumu/cpu")
    def api_mumu_cpu(body: MumuCpuBody) -> dict:
        try:
            return state.mumu_fix_cpu(body.index, body.keys)
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/mumu/cap")
    def api_mumu_cap(body: MumuCapBody) -> dict:
        try:
            return state.mumu_cap_cpu(body.index, body.percent)
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/mumu/window")
    def api_mumu_window(body: MumuWindowBody) -> dict:
        try:
            return state.mumu_window(body.index, body.action)
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/mumu/tool")
    def api_mumu_tool(body: MumuToolBody) -> dict:
        try:
            return state.mumu_tool(body.index, body.name)
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/mumu/windows")
    def api_mumu_windows(body: MumuWindowsBody) -> dict:
        try:
            return state.mumu_window_all(body.action)
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/mumu/tile")
    def api_mumu_tile() -> dict:
        try:
            return state.mumu_tile()
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/mumu/rename")
    def api_mumu_rename(body: MumuRenameBody) -> dict:
        try:
            return state.mumu_rename(body.index, body.name)
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/mumu/setting")
    def api_mumu_setting(body: MumuSettingBody) -> dict:
        try:
            return state.mumu_setting(body.index, body.key, body.value)
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/mumu/app")
    def api_mumu_app(index: int = 0) -> dict:
        try:
            return state.mumu_app_state(index)
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/mumu/app")
    def api_mumu_app_control(body: MumuAppBody) -> dict:
        try:
            return state.mumu_app(body.index, body.action)
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    # -- probe ---------------------------------------------------------
    @app.get("/api/devices")
    def api_devices() -> dict:
        try:
            return {"devices": state.scan_devices()}
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/probe")
    def api_probe() -> dict:
        try:
            return {"results": state.probe()}
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except AdbError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    # -- engine --------------------------------------------------------
    @app.post("/api/engine/start")
    def api_start(body: StartBody) -> dict:
        try:
            return state.engine_start(body.dry)
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/engine/stop")
    def api_stop() -> dict:
        return state.engine_stop()

    @app.post("/api/engine/pause")
    def api_pause(body: PauseBody) -> dict:
        try:
            return state.engine_pause(body.paused)
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/engine/finish")
    def api_finish(body: FinishBody) -> dict:
        """Stop after this run: let it end on its own, then no auto-restart."""
        try:
            return state.engine_finish(body.on)
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/engine/reset")
    def api_reset() -> dict:
        try:
            return state.engine_reset()
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/routine/run")
    def api_routine_run() -> dict:
        """Run one full routine pass: resets the scene when possible and starts the engine."""
        try:
            return state.engine_run_routine()
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/fullauto/state")
    def api_fullauto_state() -> dict:
        """Full auto plan status: active, current phase, round, passes and reason."""
        return state.fullauto_status()

    @app.post("/api/fullauto/start")
    def api_fullauto_start(body: dict | None = None) -> dict:
        """Start the self-driving loop: kingdom, missions, gifts, arena, stages, collect, level up, repeat."""
        rounds = None
        if body:
            try:
                rounds = int(body.get("rounds", 0))
            except (TypeError, ValueError) as exc:
                raise HTTPException(status_code=400, detail="rounds must be a number") from exc
        try:
            return state.fullauto_start(rounds)
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/fullauto/stop")
    def api_fullauto_stop() -> dict:
        """Stop the self-driving loop after the current pass."""
        try:
            return state.fullauto_stop()
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/webhook/test")
    def api_webhook_test(body: WebhookTestBody | None = None) -> dict:
        """POST a test notification now. Delivery problems come back as ok false, never a 500."""
        url = body.url if body is not None else None
        return state.webhook_test(url)

    # -- macros --------------------------------------------------------
    @app.get("/api/macros")
    def api_macros() -> dict:
        return {"macros": state.list_macros(), "macro": state.macro_status()}

    @app.post("/api/macros")
    def api_macro_save(body: MacroBody) -> dict:
        """Save a recorded tap/swipe sequence under a name."""
        try:
            saved = state.save_macro(body.name, body.steps)
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"macro": saved, "macros": state.list_macros()}

    @app.post("/api/macros/stop")
    def api_macro_stop() -> dict:
        """Stop the macro that is playing now."""
        return state.stop_macro()

    @app.post("/api/macros/{name}/play")
    def api_macro_play(name: str, body: MacroPlayBody | None = None) -> dict:
        """Play a saved macro on the device; refused while the engine is running."""
        options = body or MacroPlayBody()
        try:
            return state.play_macro(name, loops=options.loops, speed=options.speed)
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.delete("/api/macros/{name}")
    def api_macro_delete(name: str) -> dict:
        try:
            removed = state.delete_macro(name)
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if not removed:
            raise HTTPException(status_code=404, detail=f"no macro named {name}")
        return {"deleted": name, "macros": state.list_macros()}

    # -- config --------------------------------------------------------
    @app.get("/api/config")
    def api_config() -> dict:
        return state.config_json()

    @app.put("/api/config")
    def api_config_put(body: dict) -> dict:
        try:
            return state.set_config(body)
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    # -- profiles ------------------------------------------------------
    @app.get("/api/profiles")
    def api_profiles() -> dict:
        return {"profiles": state.list_profiles()}

    @app.post("/api/profiles/{name}")
    def api_profile_save(name: str) -> dict:
        try:
            return {"profiles": state.save_profile(name)}
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/presets")
    def api_presets() -> list[dict]:
        return state.list_presets()

    @app.post("/api/presets/{name}/load")
    def api_preset_load(name: str) -> dict:
        try:
            config = state.load_preset(name)
        except StateError as exc:
            raise HTTPException(status_code=404 if "no preset" in str(exc) else 400, detail=str(exc)) from exc
        return {"config": config, "presets": state.list_presets()}

    @app.post("/api/profiles/{name}/load")
    def api_profile_load(name: str) -> dict:
        try:
            config = state.load_profile(name)
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"config": config, "profiles": state.list_profiles()}

    @app.delete("/api/profiles/{name}")
    def api_profile_delete(name: str) -> dict:
        try:
            return {"profiles": state.delete_profile(name)}
        except StateError as exc:
            missing = "no profile named" in str(exc)
            raise HTTPException(status_code=404 if missing else 400, detail=str(exc)) from exc

    # -- templates -----------------------------------------------------
    @app.get("/api/templates")
    def api_templates() -> list[dict]:
        return state.snapshot()["templates"]

    @app.get("/api/templates/check")
    def api_templates_check() -> Response:
        """Score every template on the current frame (declared before /{name} so it is not a template name)."""
        try:
            return JSONResponse(content=state.check_templates(), headers={"Cache-Control": "no-store"})
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except AdbError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.get("/api/templates/health")
    def api_templates_health() -> Response:
        """Template wiring summary: referenced vs stored, missing names and duplicate PNGs."""
        return JSONResponse(content=state.template_health(), headers={"Cache-Control": "no-store"})

    @app.get("/api/templates/quality")
    def api_templates_quality() -> Response:
        """Template crop diagnostics: size, contrast and sharpness without a frame."""
        return JSONResponse(content=state.template_quality(), headers={"Cache-Control": "no-store"})

    @app.get("/api/templates/{name}")
    def api_template_png(name: str, t: float = Query(default=0.0)) -> Response:
        try:
            path = state.store.png_path(name)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if not path.is_file():
            raise HTTPException(status_code=404, detail="no such template")
        return Response(content=path.read_bytes(), media_type="image/png",
                        headers={"Cache-Control": "no-store"})

    @app.post("/api/templates")
    def api_template_save(body: TemplateBody) -> dict:
        try:
            return state.save_template(body.name, body.png)
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.delete("/api/templates/{name}")
    def api_template_delete(name: str) -> dict:
        try:
            return state.delete_template(name)
        except StateError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/templates/rename")
    def api_template_rename(body: TemplateRenameBody) -> dict:
        try:
            return state.rename_template(body.old, body.new)
        except StateError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    # -- diagnostics ---------------------------------------------------
    @app.get("/api/doctor")
    def api_doctor() -> dict:
        return state.doctor()

    @app.get("/api/diagnostics")
    def api_diagnostics() -> Response:
        """One downloadable bundle: engine, schedule, template checks and recent events (no config secrets)."""
        snap = state.snapshot()
        _, events = state.log.since(0)
        body = build_diagnostics(snap, state.template_health(), state.template_quality(), events)
        now = datetime.now()
        stamp = now.strftime("%Y%m%d-%H%M%S")
        return JSONResponse(content=body, headers={
            "Cache-Control": "no-store",
            "Content-Disposition": f'attachment; filename="crk-diagnostics-{stamp}.json"',
        })

    @app.get("/api/backup")
    def api_backup() -> Response:
        """One zip with config, templates, macros, profiles, app settings, run history and schedule counter."""
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("config/crk_config.json",
                             json.dumps(state.config_json(), indent=2, ensure_ascii=False))
            app_path = app_settings.settings_path(state.home)
            if app_path.is_file():
                archive.write(app_path, "config/app.json")
            for info in state.store.list():
                try:
                    archive.write(state.store.png_path(info.name), f"templates/{info.name}.png")
                except OSError:
                    continue
            for row in state.list_macros():
                path = state.macros.folder / f"{row['name']}.json"
                if path.is_file():
                    archive.write(path, f"macros/{row['name']}.json")
            profiles_dir = state._profiles_dir()
            for name in state.list_profiles():
                path = profiles_dir / f"{name}.json"
                if path.is_file():
                    archive.write(path, f"profiles/{name}.json")
            for name in ("runs.jsonl", "schedule.json"):
                path = state.reports_dir / name
                if path.is_file():
                    archive.write(path, f"reports/{name}")
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        filename = f"crk-wraith-backup-{stamp}.zip"
        return Response(content=buffer.getvalue(), media_type="application/zip",
                        headers={"Content-Disposition": f'attachment; filename="{filename}"',
                                 "Cache-Control": "no-store"})

    @app.post("/api/restore")
    async def api_restore(request: Request) -> JSONResponse:
        """Apply a backup zip: templates, config, macros, profiles, app settings and schedule counter.
        History rows are merged, never dropped."""
        raw = await request.body()
        if not raw:
            raise HTTPException(status_code=400, detail="empty body")
        try:
            archive = zipfile.ZipFile(io.BytesIO(raw))
        except zipfile.BadZipFile:
            raise HTTPException(status_code=400, detail="body is not a zip archive") from None
        names = archive.namelist()
        allowed = ("config", "templates", "reports", "macros", "profiles")
        if not names or not all(name.split("/", 1)[0] in allowed for name in names):
            raise HTTPException(status_code=400, detail="not a CRK Wraith backup zip")

        restored: dict = {"config": False, "templates": [], "macros": [], "profiles": [],
                          "app_settings": False, "history_added": 0, "schedule": False}
        if "config/crk_config.json" in names:
            try:
                state.set_config(json.loads(archive.read("config/crk_config.json")))
                restored["config"] = True
            except (ValueError, StateError, zipfile.BadZipFile, OSError) as err:
                raise HTTPException(status_code=400, detail=f"config in the backup is invalid: {err}") from None
        if "config/app.json" in names:
            try:
                saved_app = json.loads(archive.read("config/app.json"))
            except (ValueError, zipfile.BadZipFile, OSError):
                saved_app = None
            if isinstance(saved_app, dict):
                try:
                    state.restore_app_settings(saved_app)
                    restored["app_settings"] = True
                except StateError:
                    pass
        for info in archive.infolist():
            if not info.filename.startswith("templates/") or not info.filename.endswith(".png"):
                continue
            name = Path(info.filename).name[:-4]
            if not name:
                continue
            try:
                state.store.save_png(name, archive.read(info))
            except (ValueError, zipfile.BadZipFile, OSError):
                continue
            restored["templates"].append(name)
        for info in archive.infolist():
            if not info.filename.startswith("macros/") or not info.filename.endswith(".json"):
                continue
            name = Path(info.filename).name[:-5]
            if not name:
                continue
            try:
                payload = json.loads(archive.read(info))
            except (ValueError, zipfile.BadZipFile, OSError):
                continue
            steps = payload.get("steps") if isinstance(payload, dict) else payload
            try:
                saved_macro = state.macros.save(name, steps)
            except (ValueError, OSError):
                continue
            restored["macros"].append(saved_macro["name"])
        for info in archive.infolist():
            if not info.filename.startswith("profiles/") or not info.filename.endswith(".json"):
                continue
            name = Path(info.filename).name[:-5]
            if not name:
                continue
            try:
                payload = json.loads(archive.read(info))
            except (ValueError, zipfile.BadZipFile, OSError):
                continue
            try:
                restored["profiles"].append(state.restore_profile(name, payload))
            except (StateError, OSError):
                continue
        if "reports/runs.jsonl" in names:
            rows = []
            try:
                text = archive.read("reports/runs.jsonl").decode("utf-8", "replace")
            except (zipfile.BadZipFile, OSError):
                text = ""
            for line in text.splitlines():
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict):
                    rows.append(row)
            if state.engine is not None:
                restored["history_added"] = state.engine.merge_history(rows)
        if "reports/schedule.json" in names:
            try:
                saved = json.loads(archive.read("reports/schedule.json"))
                state.set_scheduled_runs(saved.get("runs_done", 0) if isinstance(saved, dict) else 0)
                restored["schedule"] = True
            except (ValueError, zipfile.BadZipFile, OSError):
                pass
        state.log.info(f"backup restored — {len(restored['templates'])} templates, "
                       f"{len(restored['macros'])} macros, {len(restored['profiles'])} profiles, "
                       f"{restored['history_added']} new runs")
        return JSONResponse(restored)

    @app.delete("/api/history")
    def api_history_clear() -> Response:
        """Forget the finished-run history and delete reports/runs.jsonl."""
        removed = state.clear_run_history()
        return JSONResponse(content={"removed": removed, "count": 0}, headers={"Cache-Control": "no-store"})

    @app.post("/api/history/annotate")
    def api_history_annotate(body: AnnotateRunBody) -> Response:
        """Attach or clear a lowercase tag and short note on one finished run."""
        try:
            row = state.annotate_run(body.started_at, body.ended_at, body.tag, body.note)
        except StateError as exc:
            missing = "no finished run matches" in str(exc)
            raise HTTPException(status_code=404 if missing else 400, detail=str(exc)) from exc
        return JSONResponse(content={"run": row}, headers={"Cache-Control": "no-store"})

    @app.post("/api/history/delete")
    def api_history_delete(body: RunKeyBody) -> Response:
        """Delete one finished run from the history and reports/runs.jsonl."""
        try:
            removed = state.delete_run(body.started_at, body.ended_at)
        except StateError as exc:
            missing = "no finished run matches" in str(exc)
            raise HTTPException(status_code=404 if missing else 400, detail=str(exc)) from exc
        return JSONResponse(content={"deleted": removed}, headers={"Cache-Control": "no-store"})

    @app.get("/api/report/frames")
    def api_report_frames() -> Response:
        """Saved stop frames, newest first (bounded to the last 10)."""
        frames = state.list_stop_frames()
        body = {"frames": frames, "count": len(frames), "latest": frames[0]["name"] if frames else None}
        return JSONResponse(content=body, headers={"Cache-Control": "no-store"})

    @app.delete("/api/report/frames")
    def api_report_frames_clear() -> Response:
        """Delete every saved stop frame; the report frame list is empty afterwards."""
        removed = state.clear_stop_frames()
        return JSONResponse(content={"removed": removed, "count": 0}, headers={"Cache-Control": "no-store"})

    @app.get("/api/report/frames/latest")
    def api_report_frame_latest() -> Response:
        path = state.latest_stop_frame_path()
        if path is None:
            raise HTTPException(status_code=404, detail="no stop frame saved yet")
        return Response(content=path.read_bytes(), media_type="image/png", headers={"Cache-Control": "no-store"})

    @app.delete("/api/report/frames/{name}")
    def api_stop_frame_delete(name: str) -> dict:
        if not state.delete_stop_frame(name):
            raise HTTPException(status_code=404, detail="no such stop frame")
        return {"removed": name, "count": len(state.list_stop_frames())}

    @app.get("/api/report/frames/{name}")
    def api_report_frame(name: str) -> Response:
        path = state.stop_frame_path(name)
        if path is None:
            raise HTTPException(status_code=404, detail="no such stop frame")
        return Response(content=path.read_bytes(), media_type="image/png", headers={"Cache-Control": "no-store"})

    @app.get("/api/history/summary")
    def api_history_summary() -> Response:
        runs = (state.snapshot().get("engine") or {}).get("history") or []
        return JSONResponse(content=summarize_history(runs), headers={"Cache-Control": "no-store"})

    @app.get("/api/history/compare")
    def api_history_compare() -> Response:
        runs = (state.snapshot().get("engine") or {}).get("history") or []
        return JSONResponse(content=compare_latest_runs(runs), headers={"Cache-Control": "no-store"})

    @app.get("/api/history/vs-average")
    def api_history_vs_average() -> Response:
        runs = (state.snapshot().get("engine") or {}).get("history") or []
        return JSONResponse(content=compare_latest_vs_average(runs), headers={"Cache-Control": "no-store"})

    @app.get("/api/history/breakdown")
    def api_history_breakdown() -> Response:
        runs = (state.snapshot().get("engine") or {}).get("history") or []
        return JSONResponse(content=breakdown_history(runs), headers={"Cache-Control": "no-store"})

    @app.get("/api/history/export")
    def api_history_export(fmt: str = Query(default="csv", alias="format"),
                           tag: str = Query(default=""), q: str = Query(default="")) -> Response:
        runs = (state.snapshot().get("engine") or {}).get("history") or []
        filtered = bool(str(tag or "").strip() or str(q or "").strip())
        if filtered:
            runs = filter_history(runs, tag=tag, q=q)
        if fmt.lower() == "json":
            payload = {"runs": runs, "summary": summarize_history(runs)}
            if filtered:
                payload["filter"] = {"tag": str(tag or "").strip(), "q": str(q or "").strip()}
            return JSONResponse(content=payload, headers={"Cache-Control": "no-store"})
        now = datetime.now()
        stamp = now.strftime("%Y%m%d-%H%M%S")
        if fmt.lower() in {"md", "markdown"}:
            body = render_history_markdown(runs, now.isoformat(timespec="seconds"))
            return Response(content=body, media_type="text/markdown; charset=utf-8",
                            headers={"Cache-Control": "no-store",
                                     "Content-Disposition": f'attachment; filename="crk-history-{stamp}.md"'})
        return Response(content=render_history_csv(runs), media_type="text/csv; charset=utf-8",
                        headers={"Cache-Control": "no-store",
                                 "Content-Disposition": f'attachment; filename="crk-history-{stamp}.csv"'})

    @app.get("/api/report")
    def api_report(fmt: str = Query(default="json", alias="format")) -> Response:
        if fmt.lower() in {"html", "htm"}:
            now = datetime.now()
            stamp = now.strftime("%Y%m%d-%H%M%S")
            snap = state.snapshot()
            report = build_report(snap, now.isoformat(timespec="seconds"))
            runs = (snap.get("engine") or {}).get("history") or []
            if runs:
                avg = round(sum(float(r.get("duration_s") or 0) for r in runs) / len(runs), 1)
                clean = sum(1 for r in runs if not str(r.get("stop_reason") or "").strip())
                report["history_line"] = (f"{len(runs)} runs · average {avg} s · {clean} clean"
                                          " · markdown copy: /api/history/export?format=md")
            body = render_html(report)
            return Response(content=body, media_type="text/html; charset=utf-8",
                            headers={"Cache-Control": "no-store",
                                     "Content-Disposition": f'attachment; filename="crk-report-{stamp}.html"'})
        if fmt.lower() in {"md", "markdown"}:
            now = datetime.now()
            stamp = now.strftime("%Y%m%d-%H%M%S")
            body = render_markdown(build_report(state.snapshot(), now.isoformat(timespec="seconds")))
            return Response(content=body, media_type="text/markdown; charset=utf-8",
                            headers={"Cache-Control": "no-store",
                                     "Content-Disposition": f'attachment; filename="crk-report-{stamp}.md"'})
        return JSONResponse(content=state.report(), headers={"Cache-Control": "no-store"})

    # -- log -----------------------------------------------------------
    @app.get("/api/events")
    def api_events(since: int = Query(default=0, ge=0)) -> dict:
        cursor, events = state.log.since(since)
        return {"cursor": cursor, "events": events}

    return app
