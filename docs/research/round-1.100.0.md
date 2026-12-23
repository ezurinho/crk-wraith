# Round 1.100.0 research — window title state, tray state icons, command palette, MuMu tips, sixteen dailies

What I looked at on the web before building this round, and what came out of it.

## 1. The hidden tray window has the same title as the app window

- Microsoft Learn, `EnumWindows` —
  https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-enumwindows
  `EnumWindows` walks every top-level window in Z-order and hands each HWND to a
  callback; `GetClassNameW` and `GetWindowTextW` name the class and the title.
- Microsoft Learn, `SetWindowTextW` —
  https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setwindowtextw
  `SetWindowTextW(hwnd, text)` changes the title bar of a window owned by the
  same process (it sends `WM_SETTEXT`).
- The tray icon lives in a hidden Win32 window whose class is `CRKWraithTray`
  and whose title is `CRK Wraith` — the same title as the WebView window.
  `FindWindowW(NULL, "CRK Wraith")` returns the first top-level window with that
  title, hidden or not, so the 1.99.0 taskbar progress and `wake_window` could
  land on the hidden tray window instead of the real window. A hidden-window
  test on this PC confirmed `FindWindowW` returns a hidden window with that
  title.

What 1.100.0 does with it:

- `desktop.window_matches(class_name, text, title)` is False for the tray class
  and True when the title is the base title or the base title plus ` — state`.
- `desktop.find_window(title)` now enumerates top-level windows with
  `EnumWindows` and returns the first match that is not the tray window;
  `wake_window` uses it too. A Windows test creates two hidden windows (tray
  class and a plain class) and checks the plain one is found.
- `desktop.window_title(running, paused, finishing)` gives `CRK Wraith`,
  `CRK Wraith — running`, `CRK Wraith — paused` or `CRK Wraith — finishing`.
  A 1 s `crk-title` thread (`_title_loop`) calls `SetWindowTextW` only when the
  title changes, so the taskbar hover and the title bar show the engine state.

## 2. Tray icon state

- Microsoft Learn, `NOTIFYICONDATAW` —
  https://learn.microsoft.com/en-us/windows/win32/api/shellapi/ns-shellapi-notifyicondataw
  `NIM_MODIFY` with `NIF_ICON` swaps the icon of a live tray entry; the old
  `HICON` from `LoadImageW` has to be released with `DestroyIcon`.
- The tray icon was one static cookie. `scripts/make_icon.py` now also draws
  `assets/icon-running.ico` (green dot) and `assets/icon-paused.ico` (amber
  dot) with the same seven sizes (16 to 256 px).
- `tray.state_icon_name(running, paused)` picks `icon-running`, `icon-paused`
  or `icon`; `TrayIcon._sync_icon` loads the new icon, sends `NIM_MODIFY` with
  `NIF_ICON`, keeps the old icon when Windows refuses the change, and destroys
  the old handle only when the app owns it. A custom `icon=` path still wins.
  `refresh_tooltip` runs the icon sync on every 2 s timer tick, before the
  tooltip text check, so the icon changes even when the tip text does not.

## 3. Command palette (Ctrl+K)

- VS Code user interface docs —
  https://code.visualstudio.com/docs/getstarted/userinterface
  The command palette is the one search box that reaches every command and
  view from the keyboard; the same pattern is common in desktop editors and
  launchers.
- The dashboard has four views and about two dozen buttons, and only the main
  ones had keys. The new palette (`#palette`, `#paletteInput`, `#paletteList`)
  opens with Ctrl+K / Cmd+K before the typing guard, lists every command
  (engine start or stop, pause, finish, routine, connect, auto connect, scan
  ports, find MuMu, open game, probe, save, reset draft, advanced mode, rgb
  theme, update panel, shortcut list, copy or download the report, backup zip,
  open data folder, log copy / download / clear, and the four views), filters
  as you type, moves with the arrow keys, runs with Enter or a click, and
  closes with Esc or a click on the backdrop. The `?` shortcut list names it.

## 4. MuMu tips for low CPU

- MuMu Player help, "How to improve performance when running multiple
  instances" —
  https://www.mumuplayer.com/help/win/improve-multi-instance-performance.html
  Batch settings: fewer cores and less RAM per instance; disk sharing:
  read-only system disk; display: lower resolution and dynamic frame rate;
  audio: turn off system sound.
- The Device card now has a collapsible `MuMu tips for low CPU` block
  (`#mumuTips`) with those four lines, so a multi-instance setup can be tuned
  without leaving the app.

## 5. CookieRun: Kingdom December 16 update — WafflePhone and Gift Workshop

- Patch notes 7.12 —
  https://cookierun.wiki/w/Patch_Notes_(Kingdom)/7.12
  The WafflePhone replaces CookieChat (Affection, Outings, Memories) and the
  Gift Workshop daily craft limit goes from 10 to 13.
- WafflePhone —
  https://cookierun.wiki/w/WafflePhone
  At Affection level 6 and up, Cookies give a daily gift; up to 3 Cookies give
  daily gifts every day. Players can send 20 Hearts up to 5 times a day.
- The daily checklist gains `wafflephone daily gifts` and `gift workshop crafts`
  (sixteen items now), next to `friend gifts` and `super bounties`.

## 6. pywebview window title

- pywebview API —
  https://pywebview.flowrl.com/api/
  `create_window(title, url, ...)` sets the native window title; the title
  stays a plain string the app can change later with `SetWindowTextW`, and
  `find_window` matches both the plain title and the ` — state` suffix.

## Sources

- https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-enumwindows
- https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setwindowtextw
- https://learn.microsoft.com/en-us/windows/win32/api/shellapi/ns-shellapi-notifyicondataw
- https://code.visualstudio.com/docs/getstarted/userinterface
- https://www.mumuplayer.com/help/win/improve-multi-instance-performance.html
- https://cookierun.wiki/w/Patch_Notes_(Kingdom)/7.12
- https://cookierun.wiki/w/WafflePhone
- https://pywebview.flowrl.com/api/
