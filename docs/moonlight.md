# Streaming games with Moonlight

MyTaste already knows which games a person can play: their Steam library and their Game Pass
plan. This plan adds a way to play them. A **Stream** button on a game streams it from a gaming
PC at home to whatever screen MyTaste is open on, using the open
[Moonlight](https://moonlight-stream.org/) protocol.

**Nothing here is built.** It is a plan for when the work is picked up, with the effort for each
step. The open questions are at the end.

Games work the way films do. TMDB is the catalog for films, and Netflix or a local folder is
where a film plays. For games, **Steam and Game Pass are the catalog**, and **a gaming PC running
Sunshine is where a game plays**. MyTaste stays the catalog and never handles the video itself.

## What the research found

Researched on December 14, 2026, from the projects' documentation and source.

**Sunshine is the host.** [Sunshine](https://github.com/LizardByte/Sunshine) (LizardByte, GPL-3.0)
runs on the gaming PC and streams to any Moonlight client. It works best on Windows and Linux,
and macOS support is limited. It needs a GPU encoder (NVIDIA, AMD or Intel) for low latency. The
PC must have the games installed. A small ARM server such as a Raspberry Pi can't host Steam or
Game Pass games, but it can run MyTaste and the browser relay described below.

**Sunshine has an admin API** ([API docs](https://docs.lizardbyte.dev/projects/sunshine/latest/md_docs_2api.html)):

- It is served over HTTPS on port 47990 with a self-signed certificate. Every call uses Basic
  auth with the admin username and password set in Sunshine's web UI.
- `GET /api/apps` lists the apps Moonlight clients see. `POST /api/apps` adds an app (index `-1`)
  or updates one, `DELETE /api/apps/{index}` removes one, and `POST /api/apps/close` ends the
  running one. No endpoint starts an app: a Moonlight client does that when it connects.
- An app runs commands and **detached commands**. A Steam game is launched most reliably with
  `steam://rungameid/<appid>` as a detached command
  ([app examples](https://docs.lizardbyte.dev/projects/sunshine/latest/md_docs_2app__examples.html)).
  On Windows that is the bare URI; on Linux it is `setsid steam steam://rungameid/<appid>`, and on
  macOS `open steam://rungameid/<appid>`.
- That admin login can make the PC run **any command**, so it is as sensitive as a password to
  the PC itself.

**The official clients can't be opened from a web page.** moonlight-qt (Windows, macOS, Linux),
Moonlight for Android, iOS and tvOS, and moonlight-embedded have no URL scheme. moonlight-qt
has a command line (`moonlight stream <host> "<app>"`, plus `list` and `pair`), which only helps
on the machine running it.

**Browser clients exist, but not from the Moonlight project.**
[moonlight-web-stream](https://github.com/MrCreativ3001/moonlight-web-stream) (Rust and
TypeScript, GPL-3.0, about 800 stars, active):

- It is a small web server that pairs with Sunshine like any Moonlight client and relays the
  stream to the browser over WebRTC, with a WebSocket fallback.
- It supports gamepads (the Gamepad API), Keyboard Lock, its own users and roles, sign-in through
  a reverse proxy's username header, a URL path prefix, and Docker.
- Gamepads and Keyboard Lock need HTTPS. WebRTC needs a UDP port range, plus a TURN server on
  networks that block UDP.
- It has **no link that starts a given app**: the person picks the host and the app in its own
  UI.

[linckosz/moonlight-web](https://github.com/linckosz/moonlight-web) is a similar project built on
moonlight-common-c. Writing our own browser client would mean porting Moonlight's RTSP, ENet and
RTP protocol to WebRTC. That is months of work, so it is out of scope.

## The shape

```
browser ── MyTaste (catalog, Stream button) ── Sunshine admin API (apps)
   │
   └── WebRTC ── moonlight-web-stream (relay) ── Moonlight protocol ── Sunshine (gaming PC)
```

- **MyTaste** connects to the Sunshine admin API to learn and manage which games the PC can
  stream. It shows a Stream button on those games, and the button opens the relay.
- **The relay** is moonlight-web-stream, run beside MyTaste as a separate process or container.
  It pairs with Sunshine once. Because MyTaste only links to it and never imports or bundles it,
  its GPL license doesn't affect MyTaste's MIT license. The Docker Compose example can list it as
  a second, optional service.
- **The relay only forwards video that Sunshine has already encoded**, so it needs little CPU.
  A Raspberry Pi 5 is enough. This should be measured in step 0.

## Order of work

Estimates are for one engineer and include tests, documentation and a design pass for the
visible parts.

### 0. Spike (about 1 day, once a host PC exists)

- Install Sunshine on the gaming PC and moonlight-web-stream next to MyTaste, then pair them.
- Stream one Steam game and measure latency, picture quality and the relay's CPU use, on desktop
  Chrome, iPad Safari and iPhone Safari, both at home and over a VPN such as Tailscale.
- Write down the setup steps for `docs/deployment.md`.
- Stop if the experience isn't good enough. Nothing in MyTaste has changed yet.

### 1. A streaming PC and a Stream button (3 to 4 days)

- **Connect a streaming PC.** On the Services page the owner or an admin adds a **Streaming
  PC**: a name, the Sunshine address, the admin login, and the relay's address. The login is
  stored on the server like the Steam Web API key and is never sent to the browser or written
  to logs. The certificate is pinned on first use, because Sunshine's is self-signed.
- **Learn what the PC can stream.** MyTaste reads `GET /api/apps` when the PC is connected and
  again after a while. An app matches a game by the Steam app ID in a `steam://rungameid/`
  command, or else by its name and the game's title. `Desktop` and other apps that don't match
  are ignored.
- **Show it.** A matched game gets an **On <PC name>** mark on its cover, next to the Steam and
  Game Pass logos. In its details, **Stream** appears beside **Open in Steam** and opens the
  relay in a new tab. A sidebar option and a **Streamable** collection under Yours narrow the
  list to those games.
- **Fail quietly.** If the PC is asleep or Sunshine is unreachable, the marks stay as they were
  last seen, and the details say the PC is offline. Games still browse as before.

### 2. One click for any owned Steam game (3 to 5 days, plus upstream review)

- **Add the app when needed.** When someone presses Stream on an owned Steam game the PC doesn't
  list yet, MyTaste adds a Sunshine app named after the game. Its only detached command is the
  `steam://rungameid/<appid>` form for the PC's OS, and its cover is the game's cover. MyTaste
  never writes any other command. It only removes apps it created (it remembers their names),
  and a setting turns adding apps off.
- **Start it directly.** Add a link to moonlight-web-stream that opens a host and starts an app,
  for example `/stream?host=<id>&app=<name>`, and offer it upstream as a pull request. Until the
  pull request is merged, MyTaste opens the relay's host page and the person picks the game
  there.
- If the Steam library on the PC doesn't have the game installed, Steam offers to install it on
  the PC. The details should say so instead of promising instant play.

### 3. Polish (3 to 5 days)

- **Game Pass games.** On Windows these start through `shell:AppsFolder\<AUMID>`. The Microsoft
  Store catalog MyTaste reads gives a product ID but not the package's app ID, so this needs a
  new lookup or a manual mapping. It is the least certain part of the plan.
- **Who may stream.** Choose which people at home may use each streaming PC, the same way
  libraries are given to members. Map MyTaste users to relay users through the relay's
  reverse-proxy sign-in, so people don't sign in twice.
- **Phones and tablets.** Check touch controls and gamepads on iOS and iPadOS Safari, which has
  no Keyboard Lock, and on Android Chrome. Keep the Stream button usable from a TV browser.
- **Away from home.** Document a TURN server for networks that block UDP, for people who stream
  outside their home network or VPN.

**Total:** a first version (steps 0 and 1) is about a week. All four steps are about two to
three weeks.

## Security and operations

- The Sunshine admin login can run commands on the PC, so only the owner and admins can connect
  a streaming PC, and MyTaste only writes Steam launch URIs (and Game Pass launch commands in
  step 3). This needs its own review before step 2 ships.
- The relay must be served over HTTPS for gamepads and Keyboard Lock. Behind a reverse proxy
  that already serves MyTaste over HTTPS, it can live on its own port or path
  (`url_path_prefix`).
- WebRTC needs a small UDP port range open on the machine running the relay, only to the home
  network or VPN unless streaming from outside is wanted.
- The relay keeps its own pairing certificate and users. Back them up with MyTaste's database.

## Open questions

- **Which PC.** Windows is the best supported host and the only one for Game Pass. A Linux PC
  covers Steam, and a Mac covers only the Steam games that run on macOS.
- **Which relay.** moonlight-web-stream fits best today: it has users, proxy sign-in and Docker.
  linckosz/moonlight-web should be compared in the spike.
- **Where the button goes.** Stream could replace Open in Steam as the main action on games the
  PC has. That is a design decision for step 1.
- **Native clients.** People who already use the Moonlight app on a TV or phone could get a
  "Open Moonlight and choose <app>" hint instead of the browser relay. Without a URL scheme,
  that is as far as MyTaste can go.
