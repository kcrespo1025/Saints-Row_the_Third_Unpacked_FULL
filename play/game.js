(function () {
  "use strict";
  var scene = new THREE.Scene();
  scene.background = new THREE.Color(0x8fb8dd);
  scene.fog = new THREE.Fog(0x8fb8dd, 300, 1400);

  var camera = new THREE.PerspectiveCamera(75, window.innerWidth / window.innerHeight, 0.1, 4000);
  camera.rotation.order = 'YXZ';

  var renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setSize(window.innerWidth, window.innerHeight);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.outputEncoding = THREE.sRGBEncoding;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  document.body.appendChild(renderer.domElement);

  scene.add(new THREE.HemisphereLight(0xffffff, 0x3a3a40, 0.9));
  var sun = new THREE.DirectionalLight(0xfff0cf, 1.3);
  sun.position.set(250, 500, -150);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  sun.shadow.camera.left = -300; sun.shadow.camera.right = 300;
  sun.shadow.camera.top = 300; sun.shadow.camera.bottom = -300;
  sun.shadow.camera.far = 1200;
  scene.add(sun);

  var ground = new THREE.Mesh(
    new THREE.PlaneGeometry(3000, 3000),
    new THREE.MeshLambertMaterial({ color: 0x39412f, polygonOffset: true, polygonOffsetFactor: 2, polygonOffsetUnits: 2 })
  );
  ground.rotation.x = -Math.PI / 2;
  ground.receiveShadow = true;
  scene.add(ground);

  function matColor(name) {
    var h = 0;
    for (var i = 0; i < name.length; i++) h = ((h << 5) - h + name.charCodeAt(i)) | 0;
    var hue = ((h % 10000) + 10000) % 10000 / 10000;
    return new THREE.Color().setHSL(hue, 0.5, 0.55);
  }

  var ANISO = (renderer.capabilities && renderer.capabilities.getMaxAnisotropy) ?
    Math.min(8, renderer.capabilities.getMaxAnisotropy()) : 8;
  var texCache = {};
  var realTexCache = {};

  function speckle(g, n, a, light) {
    for (var i = 0; i < n; i++) {
      var v = light + Math.random() * a;
      g.fillStyle = 'rgb(' + v + ',' + v + ',' + v + ')';
      g.globalAlpha = 0.1;
      g.fillRect(Math.random() * 256, Math.random() * 256, 2, 2);
    }
    g.globalAlpha = 1;
  }
  function grime(g, n, alpha) {
    for (var i = 0; i < n; i++) {
      g.fillStyle = 'rgba(0,0,0,' + (Math.random() * alpha) + ')';
      g.fillRect(Math.random() * 256, Math.random() * 256, 3 + Math.random() * 14, 3 + Math.random() * 8);
    }
  }
  function drawBrick(g) {
    var bh = 16, bw = 32, rows = 256 / bh;
    g.fillStyle = '#a89b8c'; g.fillRect(0, 0, 256, 256);
    for (var y = 0; y < rows; y++) {
      var off = (y % 2) * (bw / 2);
      for (var x = -bw; x < 256; x += bw) {
        var v = 150 + ((x * 13 + y * 7) % 40) - 20;
        g.fillStyle = 'rgb(' + v + ',' + (v * 0.42) + ',' + (v * 0.3) + ')';
        g.fillRect(x + off, y * bh + 2, bw - 3, bh - 3);
      }
    }
    grime(g, 60, 0.05);
  }
  function drawConcrete(g) {
    g.fillStyle = '#8f9296'; g.fillRect(0, 0, 256, 256);
    speckle(g, 800, 26, 90);
    g.strokeStyle = 'rgba(50,52,55,0.55)'; g.lineWidth = 2;
    g.strokeRect(0.5, 0.5, 255, 255);
    g.beginPath();
    g.moveTo(128, 0); g.lineTo(128, 256);
    g.moveTo(0, 128); g.lineTo(256, 128);
    g.stroke();
  }
  function drawGlass(g) {
    var gr = g.createLinearGradient(0, 0, 0, 256);
    gr.addColorStop(0, '#7fb2d4'); gr.addColorStop(0.5, '#4a7391'); gr.addColorStop(1, '#1c2f3e');
    g.fillStyle = gr; g.fillRect(0, 0, 256, 256);
    g.fillStyle = 'rgba(255,255,255,0.09)';
    g.fillRect(20, 12, 80, 120);
    g.strokeStyle = 'rgba(10,16,22,0.7)'; g.lineWidth = 3;
    var cw = 64, ch = 64;
    for (var x = 0; x <= 256; x += cw) { g.beginPath(); g.moveTo(x, 0); g.lineTo(x, 256); g.stroke(); }
    for (var y = 0; y <= 256; y += ch) { g.beginPath(); g.moveTo(0, y); g.lineTo(256, y); g.stroke(); }
  }
  function drawRoof(g) {
    g.fillStyle = '#3e4138'; g.fillRect(0, 0, 256, 256);
    var r = 32;
    for (var y = 0; y <= 256; y += r) {
      var off = (y / r) % 2 * 32;
      g.fillStyle = 'rgba(0,0,0,0.35)';
      g.fillRect(0, y + r - 4, 256, 4);
      g.fillStyle = 'rgba(90,96,84,0.5)';
      g.fillRect(off, y + 6, 256 - off, 2);
    }
    speckle(g, 500, 14, 40);
  }
  function drawMetal(g) {
    g.fillStyle = '#6d7073'; g.fillRect(0, 0, 256, 256);
    speckle(g, 1200, 10, 80);
    g.fillStyle = 'rgba(30,30,32,0.6)';
    for (var x = 0; x < 256; x += 32) g.fillRect(x, 0, 2, 256);
    g.fillStyle = 'rgba(255,255,255,0.12)';
    for (var x = 0; x < 256; x += 32) g.fillRect(x + 2, 0, 1, 256);
  }
  function drawGrime(g) {
    g.fillStyle = '#2c2e2b'; g.fillRect(0, 0, 256, 256);
    for (var i = 0; i < 40; i++) {
      g.fillStyle = 'rgba(0,0,0,' + (0.05 + Math.random() * 0.2) + ')';
      g.beginPath();
      g.ellipse(Math.random() * 256, Math.random() * 256, 10 + Math.random() * 50, 4 + Math.random() * 30, Math.random() * 3, 0, 6.2832);
      g.fill();
    }
    speckle(g, 400, 12, 40);
  }
  function drawStucco(g, name) {
    var h = 0;
    for (var i = 0; i < name.length; i++) h = ((h << 5) - h + name.charCodeAt(i)) | 0;
    var hue = ((h % 100) + 100) % 100 / 100;
    var col = new THREE.Color().setHSL(hue, 0.25, 0.62);
    g.fillStyle = '#' + col.getHexString();
    g.fillRect(0, 0, 256, 256);
    speckle(g, 700, 20, 70);
    g.strokeStyle = 'rgba(0,0,0,0.15)';
    g.beginPath(); g.moveTo(0, 128); g.lineTo(256, 128); g.stroke();
  }

  function makeTex(name) {
    if (texCache[name]) return texCache[name];
    var url = 'models/textures/' + name;
    var t;
    if (manifest.indexOf(name) >= 0) {
      t = new THREE.TextureLoader().load(url, function (tex) {
        tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
        tex.anisotropy = ANISO;
        tex.encoding = THREE.sRGBEncoding;
      });
      t.wrapS = t.wrapT = THREE.RepeatWrapping;
      t.anisotropy = ANISO;
      texCache[name] = t;
      return t;
    }
    var c = document.createElement('canvas'); c.width = 256; c.height = 256;
    var g = c.getContext('2d');
    var n = name.toLowerCase();
    if (n.indexOf('glass') >= 0 || n.indexOf('window') >= 0) drawGlass(g);
    else if (n.indexOf('brick') >= 0) drawBrick(g);
    else if (n.indexOf('cement') >= 0 || n.indexOf('concrete') >= 0 || n.indexOf('stone') >= 0) drawConcrete(g);
    else if (n.indexOf('roof') >= 0 || n.indexOf('shingle') >= 0) drawRoof(g);
    else if (n.indexOf('metal') >= 0) drawMetal(g);
    else if (n.indexOf('grime') >= 0 || n.indexOf('decal') >= 0) drawGrime(g);
    else drawStucco(g, name);
    t = new THREE.CanvasTexture(c);
    t.wrapS = t.wrapT = THREE.RepeatWrapping;
    t.anisotropy = ANISO;
    texCache[name] = t;
    return t;
  }

  function parseMtl(text) {
    var map = {}, cur = null;
    var lines = text.split('\n');
    for (var i = 0; i < lines.length; i++) {
      var s = lines[i].trim();
      if (!s || s.charAt(0) === '#') continue;
      var p = s.split(/\s+/);
      if (p[0] === 'newmtl') { cur = p[1]; map[cur] = null; }
      else if (p[0] === 'map_Kd' && cur) map[cur] = p[1];
    }
    return map;
  }

  function buildOBJ(text, texMap) {
    var V = [], VT = [], VN = [];
    var faces = [];
    var cur = null;
    var lines = text.split('\n');
    for (var li = 0; li < lines.length; li++) {
      var s = lines[li].trim();
      if (!s || s.charAt(0) === '#') continue;
      var p = s.split(/\s+/);
      switch (p[0]) {
        case 'v': V.push(+p[1], +p[2], +p[3]); break;
        case 'vt': VT.push(+p[1], +p[2]); break;
        case 'vn': VN.push(+p[1], +p[2], +p[3]); break;
        case 'g':
        case 'usemtl':
          cur = p[1] || 'default';
          break;
        case 'f': {
          var fv = [];
          for (var i = 1; i < p.length; i++) {
            var c = p[i].split('/');
            fv.push([+c[0] - 1, c[1] ? +c[1] - 1 : 0, c[2] ? +c[2] - 1 : +c[0] - 1]);
          }
          for (var i = 1; i + 1 < fv.length; i++) {
            faces.push({ m: cur || 'default', a: fv[0], b: fv[i], c: fv[i + 1] });
          }
          break;
        }
      }
    }
    var WELD = 0.005;
    var grid = {};
    var remap = [];
    for (var vi = 0; vi < V.length; vi += 3) {
      var kx = Math.round(V[vi] / WELD), ky = Math.round(V[vi + 1] / WELD), kz = Math.round(V[vi + 2] / WELD);
      var key = kx + '|' + ky + '|' + kz;
      var id = grid[key];
      if (id === undefined) { id = vi; grid[key] = vi; }
      remap.push(id);
    }
    function uvDeg(i) {
      if (!VT.length) return false;
      var u = VT[i * 2], v = VT[i * 2 + 1];
      return (Math.abs(u) < 0.0005 && Math.abs(v) < 0.0005);
    }
    function triDeg(f) {
      return uvDeg(f.a[1]) && uvDeg(f.b[1]) && uvDeg(f.c[1]);
    }
    var best = {};
    for (var fi = 0; fi < faces.length; fi++) {
      var f = faces[fi];
      var ta = remap[f.a[0]], tb = remap[f.b[0]], tc = remap[f.c[0]];
      if (ta === tb || tb === tc || ta === tc) continue;
      var k = [ta, tb, tc].sort(function (x, y) { return x - y; }).join(',');
      var prev = best[k];
      if (!prev || (triDeg(prev) && !triDeg(f))) best[k] = f;
    }
    var groups = {};
    for (var key2 in best) {
      var f2 = best[key2];
      if (!groups[f2.m]) groups[f2.m] = [];
      groups[f2.m].push(f2);
    }
    var root = new THREE.Group();
    for (var name in groups) {
      var tris = groups[name];
      var pos = [], nrm = [], uv = [];
      for (var ti = 0; ti < tris.length; ti++) {
        var f3 = tris[ti];
        var idx = [f3.a, f3.b, f3.c];
        for (var j = 0; j < 3; j++) {
          var v = idx[j];
          pos.push(V[v[0] * 3], V[v[0] * 3 + 1], V[v[0] * 3 + 2]);
          var ni = v[2];
          nrm.push(ni >= 0 ? VN[ni * 3] : 0, ni >= 0 ? VN[ni * 3 + 1] : 1, ni >= 0 ? VN[ni * 3 + 2] : 0);
          uv.push(VT.length ? VT[v[1] * 2] : 0, VT.length ? VT[v[1] * 2 + 1] : 0);
        }
      }
      var geo = new THREE.BufferGeometry();
      geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
      geo.setAttribute('normal', new THREE.Float32BufferAttribute(nrm, 3));
      if (VT.length) geo.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
      geo.computeBoundingSphere();
      var texName = texMap ? (texMap[name] || '') : '';
      var mat;
      if (texName) {
        mat = new THREE.MeshLambertMaterial({
          map: makeTex(texName),
          polygonOffset: true, polygonOffsetFactor: 2, polygonOffsetUnits: 2
        });
      } else {
        mat = new THREE.MeshLambertMaterial({
          color: matColor(name),
          polygonOffset: true, polygonOffsetFactor: 2, polygonOffsetUnits: 2
        });
      }
      var mesh = new THREE.Mesh(geo, mat);
      mesh.castShadow = true;
      mesh.receiveShadow = true;
      mesh.name = name;
      root.add(mesh);
    }
    return root;
  }

  var defs = [
    { url: 'models/up02.obj', mtl: 'mtl/up02.mtl', pos: [0, 0, 0] },
    { url: 'models/up01.obj', mtl: 'mtl/up01.mtl', pos: [150, 0, -20] },
    { url: 'models/church.obj', mtl: 'mtl/church.mtl', pos: [-120, 0, 110] }
  ];
  var colliders = [];
  var manifest = [];

  function loadAll() {
    return fetch('models/textures/manifest.json')
      .then(function (r) { return r.json(); })
      .then(function (names) { manifest = names; })
      .catch(function () { manifest = []; })
      .then(function () { return loadBuildings(); });
  }

  function loadBuildings() {
    var pr = defs.map(function (d) {
      return Promise.all([fetch(d.url).then(function (r) { return r.text(); }), fetch(d.mtl).then(function (r) { return r.text(); })]).then(function (res) {
        var obj = buildOBJ(res[0], parseMtl(res[1]));
        var box = new THREE.Box3().setFromObject(obj);
        var minY = box.min.y;
        obj.position.set(d.pos[0], -minY - 0.15, d.pos[2]);
        scene.add(obj);
        var wb = new THREE.Box3().setFromObject(obj);
        wb.min.y = 0;
        colliders.push(wb);
      });
    });
    return Promise.all(pr);
  }

  var R = 1.5, EYE = 1.7, G = 30, SPEED = 7, RUN = 13, JUMP = 9.5;
  var player = { pos: new THREE.Vector3(0, EYE, -90), vel: new THREE.Vector3(), yaw: Math.PI, pitch: 0, onGround: true };

  function collide() {
    var p = player.pos;
    for (var i = 0; i < colliders.length; i++) {
      var b = colliders[i];
      var x0 = b.min.x - R, x1 = b.max.x + R, z0 = b.min.z - R, z1 = b.max.z + R;
      if (p.x < x0 || p.x > x1 || p.z < z0 || p.z > z1) continue;
      var dx0 = p.x - x0, dx1 = x1 - p.x, dz0 = p.z - z0, dz1 = z1 - p.z;
      var m = Math.min(dx0, dx1, dz0, dz1);
      if (m === dx0) p.x = x0; else if (m === dx1) p.x = x1;
      else if (m === dz0) p.z = z0; else p.z = z1;
    }
  }

  var keys = {};
  window.addEventListener('keydown', function (e) { keys[e.code] = true; });
  window.addEventListener('keyup', function (e) { keys[e.code] = false; });

  var clock = new THREE.Clock();
  var fpsEl = document.getElementById('fps');
  var frames = 0, fpsT = 0;

  function update() {
    var dt = Math.min(clock.getDelta(), 0.05);
    var speed = (keys['ShiftLeft'] || keys['ShiftRight']) ? RUN : SPEED;
    var f = keys['KeyW'] ? 1 : 0, b = keys['KeyS'] ? 1 : 0;
    var l = keys['KeyA'] ? 1 : 0, r = keys['KeyD'] ? 1 : 0;
    var fx = -Math.sin(player.yaw), fz = -Math.cos(player.yaw);
    var rx = -Math.sin(player.yaw + Math.PI / 2), rz = -Math.cos(player.yaw + Math.PI / 2);
    var mx = (f - b) * fx + (r - l) * rx;
    var mz = (f - b) * fz + (r - l) * rz;
    var len = Math.hypot(mx, mz);
    if (len > 0) { mx /= len; mz /= len; }
    player.vel.x = mx * speed;
    player.vel.z = mz * speed;
    if (keys['Space'] && player.onGround) { player.vel.y = JUMP; player.onGround = false; }
    player.vel.y -= G * dt;
    player.pos.x += player.vel.x * dt;
    player.pos.z += player.vel.z * dt;
    player.pos.y += player.vel.y * dt;
    if (player.pos.y <= EYE) { player.pos.y = EYE; player.vel.y = 0; player.onGround = true; }
    collide();
    camera.position.copy(player.pos);
    camera.rotation.set(player.pitch, player.yaw, 0);
    frames++; fpsT += dt;
    if (fpsT >= 0.5) { fpsEl.textContent = Math.round(frames / fpsT) + ' fps'; frames = 0; fpsT = 0; }
  }

  var hint = document.getElementById('hint');
  renderer.domElement.addEventListener('click', function () {
    if (renderer.domElement.requestPointerLock) renderer.domElement.requestPointerLock();
  });
  document.addEventListener('pointerlockchange', function () {
    hint.style.display = document.pointerLockElement ? 'none' : 'block';
  });
  document.addEventListener('mousemove', function (e) {
    if (!document.pointerLockElement) return;
    player.yaw -= e.movementX * 0.0022;
    player.pitch -= e.movementY * 0.0022;
    if (player.pitch > 1.5) player.pitch = 1.5;
    if (player.pitch < -1.5) player.pitch = -1.5;
  });
  window.addEventListener('resize', function () {
    camera.aspect = window.innerWidth / window.innerHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(window.innerWidth, window.innerHeight);
  });

  loadAll().then(function () {
    renderer.setAnimationLoop(function () { update(); renderer.render(scene, camera); });
  });
})();
