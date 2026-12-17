import os
import json
from aiohttp import web

# Holds the latest connected AntCloud PC and phone clients
pc_ws = None
phone_ws = None

HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0, user-scalable=no" />
<title>F1 Gyro Wheel</title>
<style>
  * { box-sizing: border-box; user-select: none; -webkit-user-select: none; touch-action: none; }
  body {
    margin: 0; height: 100vh; width: 100vw; overflow: hidden;
    background: #111; color: #fff; font-family: system-ui, sans-serif;
    display: flex; flex-direction: column;
  }
  .top-bar {
    display: flex; justify-content: space-between; align-items: center;
    padding: 8px 14px; background: #1c1c1c; font-size: 13px;
  }
  .top-bar button {
    padding: 6px 12px; border: none; border-radius: 6px;
    background: #e10600; color: #fff; font-weight: bold; font-size: 13px;
  }
  .top-bar button.secondary { background: #333; }
  .pad-area { flex: 1; display: flex; }
  .pedal {
    flex: 1; display: flex; flex-direction: column; justify-content: center; align-items: center;
    font-size: 24px; font-weight: bold; border: 2px solid #222;
  }
  #brake { background: #3b1111; }
  #brake.active { background: #c00; }
  #gas { background: #103319; }
  #gas.active { background: #0a0; }
  .center {
    width: 170px; display: flex; flex-direction: column; justify-content: space-around;
    align-items: center; padding: 10px; background: #181818;
  }
  .btn-small {
    width: 100%; padding: 14px 0; border-radius: 10px; border: none;
    background: #2b2b2b; color: #fff; font-weight: bold; font-size: 15px;
  }
  .btn-small.active { background: #0070f3; }
  #steerReadout { font-size: 18px; font-weight: bold; color: #ffd400; }
</style>
</head>
<body>
  <div class="top-bar">
    <span id="status">Disconnected</span>
    <div>
      <button id="gyroBtn">Start Gyro</button>
      <button id="calBtn" class="secondary">Zero</button>
    </div>
  </div>
  <div class="pad-area">
    <div id="brake" class="pedal">BRAKE<br>(LT)</div>
    <div class="center">
      <button id="btnY" class="btn-small">ERS / Y</button>
      <div id="steerReadout">0%</div>
      <button id="btnX" class="btn-small">GEAR - (X)</button>
      <button id="btnA" class="btn-small">GEAR + (A)</button>
      <button id="btnB" class="btn-small">DRS / B</button>
    </div>
    <div id="gas" class="pedal">GAS<br>(RT)</div>
  </div>

<script>
const statusEl = document.getElementById('status');
const readoutEl = document.getElementById('steerReadout');
let ws = null;
let zeroOffset = 0;
let currentBeta = 0;
let gyroRunning = false;

const state = { steer: 0, rt: 0, lt: 0, a: 0, b: 0, x: 0, y: 0 };

function connect() {
  const proto = location.protocol === 'https:' ? 'wss://' : 'ws://';
  ws = new WebSocket(proto + location.host + '/ws?role=phone');
  ws.onopen = () => statusEl.textContent = 'Connected';
  ws.onclose = () => { statusEl.textContent = 'Reconnecting...'; setTimeout(connect, 1500); };
}
connect();

function tiltToSteer(deg, maxAngle = 35, deadzone = 3) {
  if (Math.abs(deg) < deadzone) return 0;
  const adjusted = Math.sign(deg) * (Math.abs(deg) - deadzone);
  return Math.max(-1, Math.min(1, adjusted / (maxAngle - deadzone)));
}

function handleOrientation(e) {
  if (e.beta === null) return;
  currentBeta = e.beta;
  const rawDeg = currentBeta - zeroOffset;
  state.steer = Number(tiltToSteer(rawDeg).toFixed(3));
  readoutEl.textContent = Math.round(state.steer * 100) + '%';
}

document.getElementById('gyroBtn').addEventListener('click', () => {
  if (gyroRunning) return;
  gyroRunning = true;
  if (typeof DeviceOrientationEvent !== 'undefined' && typeof DeviceOrientationEvent.requestPermission === 'function') {
    DeviceOrientationEvent.requestPermission().then(res => {
      if (res === 'granted') window.addEventListener('deviceorientation', handleOrientation);
    });
  } else {
    window.addEventListener('deviceorientation', handleOrientation);
  }
  document.getElementById('gyroBtn').textContent = 'Gyro ON';
});

document.getElementById('calBtn').addEventListener('click', () => {
  zeroOffset = currentBeta;
});

function bindTouch(id, key) {
  const el = document.getElementById(id);
  const on = (e) => { e.preventDefault(); state[key] = 1; el.classList.add('active'); };
  const off = (e) => { e.preventDefault(); state[key] = 0; el.classList.remove('active'); };
  el.addEventListener('touchstart', on);
  el.addEventListener('touchend', off);
  el.addEventListener('touchcancel', off);
  el.addEventListener('mousedown', on);
  el.addEventListener('mouseup', off);
  el.addEventListener('mouseleave', off);
}

bindTouch('gas', 'rt');
bindTouch('brake', 'lt');
bindTouch('btnA', 'a');
bindTouch('btnB', 'b');
bindTouch('btnX', 'x');
bindTouch('btnY', 'y');

setInterval(() => {
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify(state));
  }
}, 16); // ~60 Hz
</script>
</body>
</html>
"""

async def index(request):
    return web.Response(text=HTML_PAGE, content_type='text/html')

async def ws_handler(request):
    global pc_ws, phone_ws
    role = request.query.get('role', 'phone')
    ws = web.WebSocketResponse()
    await ws.prepare(request)

    if role == 'pc':
        pc_ws = ws
        print("AntCloud PC connected")
    else:
        phone_ws = ws
        print("Phone connected")

    try:
        async for msg in ws:
            if msg.type == web.WSMsgType.TEXT:
                if role == 'phone' and pc_ws and not pc_ws.closed:
                    await pc_ws.send_str(msg.data)
    finally:
        if role == 'pc' and pc_ws is ws:
            pc_ws = None
            print("AntCloud PC disconnected")
        elif role == 'phone' and phone_ws is ws:
            phone_ws = None
            print("Phone disconnected")
    return ws

app = web.Application()
app.router.add_get('/', index)
app.router.add_get('/ws', ws_handler)

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 8080))
    web.run_app(app, host='0.0.0.0', port=port)
