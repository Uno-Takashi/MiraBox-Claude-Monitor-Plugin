// Property inspector for Claude Monitor (Unofficial; not affiliated with or endorsed by Anthropic).
// Binds every <select data-setting="name" data-default="value"> to the action's settings: a change is saved at
// once (setSettings), and the plugin redraws the key or knob. The status box asks the plugin where its inbox is
// and how fresh each source is:
//   sendToPlugin {"request": "status"} -> sendToPropertyInspector {"status": {"inbox", "configured",
//                                         "statusline", "mod", "sessions": {"busy", "waiting", "idle"}}}
"use strict";

let socket = null;
let piUUID = null;
let actionUUID = null;
let settings = {};

function fill() {
  document.querySelectorAll("[data-setting]").forEach((el) => {
    const value = settings[el.dataset.setting];
    el.value = value === undefined || value === "" ? el.dataset.default : value;
  });
}

function send(message) {
  if (socket && socket.readyState === WebSocket.OPEN) socket.send(JSON.stringify(message));
}

function save(el) {
  settings[el.dataset.setting] = el.value;
  send({ event: "setSettings", context: piUUID, payload: settings });
}

function requestStatus() {
  send({ event: "sendToPlugin", action: actionUUID, context: piUUID, payload: { request: "status" } });
}

function line(label, value) {
  const p = document.createElement("div");
  const b = document.createElement("b");
  b.textContent = label + ": ";
  p.appendChild(b);
  p.appendChild(document.createTextNode(value));
  return p;
}

function showStatus(status) {
  const box = document.getElementById("status");
  if (!box) return;
  box.textContent = "";
  box.appendChild(line("Inbox", status.inbox || "?"));
  if (!status.configured && !status.statusline && !status.mod) {
    box.appendChild(line("Set up", "run `claude-monitor bridge install` and/or install the companion mod (README)"));
  }
  box.appendChild(line("Status line bridge", status.statusline || "no reading yet"));
  box.appendChild(line("Companion mod", status.mod || "no reading yet"));
  const s = status.sessions || {};
  box.appendChild(line("Sessions", `busy ${s.busy || 0}, waiting ${s.waiting || 0}, idle ${s.idle || 0}`));
}

// Stream Dock calls this when the property inspector opens.
// eslint-disable-next-line no-unused-vars
function connectElgatoStreamDeckSocket(port, uuid, registerEvent, appInfo, actionInfo) {
  piUUID = uuid;
  try {
    const info = JSON.parse(actionInfo);
    actionUUID = info.action;
    settings = info.payload.settings || {};
  } catch (e) {
    settings = {};
  }
  fill();
  socket = new WebSocket("ws://127.0.0.1:" + port);
  socket.onopen = () => {
    send({ event: registerEvent, uuid: uuid });
    send({ event: "getSettings", context: uuid });
    requestStatus();
  };
  socket.onmessage = (message) => {
    const data = JSON.parse(message.data);
    const payload = data.payload || {};
    if (data.event === "didReceiveSettings") {
      settings = payload.settings || {};
      fill();
    } else if (data.event === "sendToPropertyInspector" && payload.status) {
      showStatus(payload.status);
    }
  };
}

document.addEventListener("change", (event) => {
  if (event.target.dataset && event.target.dataset.setting) save(event.target);
});

document.addEventListener("click", (event) => {
  if (event.target.id === "refresh") requestStatus();
});
