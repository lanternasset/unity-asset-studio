/* 自检结果面板：把 selfcheck.py 的纯文本渲染成可滚动卡片（中英双语）
 * 三个入口：
 *   __selfCheckStart()      点按钮时先开面板，别让用户对着空屏等 30 秒
 *   __selfCheckLine(line)   壳每读到一行就推进来，实时追加 + 更新进度
 *   __selfCheckDone(text)   结束：补齐整段（兼容旧壳只回调这一下）*/
(function () {
  if (window.__selfCheckDone) return;

  var T = {
    '运行时自检': 'Runtime self-check',
    '功能自检': 'Feature self-check',
    '关闭': 'Close',
    '自检': 'Self-check',
    '自检中…': 'Checking…',
    '无输出': 'No output',
    '复制全部': 'Copy all',
    '已复制': 'Copied',
    '复制失败': 'Copy failed',
    '完整报告: ': 'Full report: ',
    '面板渲染失败: ': 'Panel render failed: ',
    '准备中…': 'Starting…'
  };

  /* 项名 → 英文。详情不逐条翻，只把状态、项名、进度尾巴翻掉。 */
  var N = {
    'python': 'python', 'executable': 'executable', 'libdir': 'libdir', 'sys.path': 'sys.path',
    'Pillow': 'Pillow', 'UnityPy': 'UnityPy', 'texdec': 'texdec',
    'ffmpeg 运行': 'ffmpeg run', 'ffmpeg 转视频': 'ffmpeg video encode',
    'vgmstream CLI': 'vgmstream CLI', 'vgmstream 解码': 'vgmstream decode',
    '输出目录可写': 'output dir writable', '启动耗时': 'startup time',
    '后端模块': 'backend module', '勾选开关': 'checkbox switches',
    '组件/材质/着色器': 'components/materials/shaders',
    '模型转 GLB': 'mesh → GLB', '导出回执': 'export receipt',
    '空间预检': 'space precheck', '模型素材库': 'mesh library',
    '合并/世界变换': 'merge / world transform', '线程参数绑定': 'thread arg binding',
    '贴图关联': 'texture linking', '产物体检': 'artifact check',
    '贴图限流': 'texture downscale', '日志折叠': 'log folding',
    '格式化参数': 'format args', '流数据注册': 'stream data register',
    '合并顶点对齐': 'merged vertex alignment', '存图线程池': 'save thread pool',
    '未转换命名': 'unconverted naming',
    'HTTP 路由': 'HTTP routes', '并发 API': 'concurrent API',
    'APK 直解链路': 'APK direct-read chain', '容器识别': 'container detection',
    'RPG 密钥反推': 'RPG key recovery', '素材库规则': 'library rules',
    '贴图全链': 'texture full chain', '路径安全': 'path safety',
    '断点续跑': 'resume', 'i18n 覆盖': 'i18n coverage'
  };

  /* 详情里的固定短语（进度尾巴每行都有，必须翻） */
  var DET = [
    [/已用 /g, 'used '],
    [/ · 剩余约 /g, ' · left ~'],
    [/全部带英文/g, 'all have English'],
    [/另有 /g, '/ defs '],
    [/处函数定义/g, ''],
    [/处调用/g, ' calls'],
    [/条全过/g, ' checks passed'],
    [/项全部通过/g, ' passed'],
    [/逐像素命中/g, 'pixel-exact'],
    [/原生解码就绪/g, 'native decoder ready'],
    [/不在 libdir/g, 'not in libdir'],
    [/全源码 /g, 'whole source '],
    [/处字面量格式化逐个核对/g, ' format literals verified'],
    [/基准约 /g, 'baseline ~'],
    [/手机通常 /g, 'phone usually '],
    [/倍/g, 'x']
  ];

  function lang() {
    try {
      var q = (location.search.match(/[?&]lang=(en|zh)/) || [])[1];
      if (q === 'en' || q === 'zh') return q;
    } catch (e) {}
    try {
      if (window.AppBridge && AppBridge.lang) {
        var a = AppBridge.lang();
        if (a === 'en' || a === 'zh') return a;
      }
    } catch (e) {}
    try {
      var v = localStorage.getItem('ual_lang');
      if (v === 'en' || v === 'zh') return v;
    } catch (e) {}
    try {
      return String(navigator.language || 'zh').toLowerCase().indexOf('zh') === 0 ? 'zh' : 'en';
    } catch (e) { return 'zh'; }
  }

  var EN = lang() === 'en';

  function t(s) {
    if (!EN) return s;
    return Object.prototype.hasOwnProperty.call(T, s) ? T[s] : s;
  }

  function esc(s) {
    return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  }

  function trName(nm) {
    if (!EN) return nm;
    if (Object.prototype.hasOwnProperty.call(N, nm)) return N[nm];
    return nm;   // dlopen libxxx.so 之类保持原样
  }

  function trDetail(d) {
    if (!EN || !d) return d;
    var s = d;
    for (var i = 0; i < DET.length; i++) s = s.replace(DET[i][0], DET[i][1]);
    return s;
  }

  /* [PASS] 12/43 名字  详情 */
  var LINE_RE = /^\[(PASS|FAIL|SKIP|INFO|WARN)\]\s*(?:(\d+)\/(\d+)\s+)?([\s\S]*)$/;

  function trLine(line) {
    if (!EN) return line;
    var m;
    if ((m = line.match(/^汇总: *(.*)$/))) return 'Summary: ' + m[1];
    if (/^结论: *全部关键项通过/.test(line))
      return 'Verdict: all key checks passed — export / video / audio decode ready';
    if ((m = line.match(/^结论: *有 *(\d+) *项失败/)))
      return 'Verdict: ' + m[1] + ' check(s) failed, see [FAIL] above';
    if ((m = line.match(/^完整功能测试 */))) return line;
    m = line.match(LINE_RE);
    if (!m) return line;
    var state = m[1], k = m[2], n = m[3], rest = m[4];
    var sp = rest.indexOf('  ');
    var nm = sp < 0 ? rest : rest.slice(0, sp);
    var det = sp < 0 ? '' : trDetail(rest.slice(sp));
    return '[' + state + '] ' + (k ? k + '/' + n + ' ' : '') + trName(nm) + det;
  }

  function colorOf(line) {
    if (line.indexOf('[PASS]') === 0) return '#4ade80';
    if (line.indexOf('[FAIL]') === 0) return '#f87171';
    if (line.indexOf('[SKIP]') === 0) return '#fbbf24';
    if (line.indexOf('[WARN]') === 0) return '#fbbf24';
    if (line.indexOf('[INFO]') === 0) return '#8b98a5';
    if (/^(汇总|Summary)/.test(line)) return '#ffffff';
    if (/^(结论|Verdict)/.test(line)) return '#8fd6ff';
    if (line.indexOf('===') === 0) return '#3a4450';
    return '#c8d0d8';
  }

  var SC = { mask: null, body: null, bar: null, life: null, total: 0, startTs: 0, last: 0 };

  function fmtSec(v) {
    if (!isFinite(v) || v < 0) v = 0;
    return v < 10 ? v.toFixed(1) + 's' : Math.round(v) + 's';
  }

  function paint() {
    if (!SC.bar) return;
    var used = (Date.now() - SC.startTs) / 1000;
    var pct = SC.total ? Math.min(100, SC.last / SC.total * 100) : 0;
    SC.bar.style.width = pct.toFixed(1) + '%';
    var left = '';
    if (SC.last > 3 && SC.total > SC.last) {
      left = ' · ' + (EN ? 'left ~' : '剩余约 ') + fmtSec(used / SC.last * (SC.total - SC.last));
    }
    if (SC.life) {
      SC.life.textContent = (SC.total ? SC.last + '/' + SC.total : t('准备中…'))
        + ' · ' + (EN ? 'used ' : '已用 ') + fmtSec(used) + left;
    }
  }

  function appendLine(raw) {
    var line = trLine(String(raw).replace(/\r$/, ''));
    if (!line.trim()) {
      var gap = document.createElement('div');
      gap.style.height = '7px';
      SC.body.appendChild(gap);
      return;
    }
    var m = line.match(LINE_RE);
    if (m && m[2]) {
      SC.last = parseInt(m[2], 10) || SC.last;
      SC.total = parseInt(m[3], 10) || SC.total;
      paint();
    }
    var d = document.createElement('div');
    var strong = /^(汇总|Summary|结论|Verdict)/.test(line);
    d.style.cssText = 'color:' + colorOf(line) + ';white-space:pre-wrap;word-break:break-all;'
      + (strong ? 'font-weight:600;' : '');
    d.textContent = line;
    SC.body.appendChild(d);
    try { SC.body.scrollTop = SC.body.scrollHeight; } catch (e) {}
  }

  function build() {
    var old = document.getElementById('ualChkPanel');
    if (old) old.parentNode.removeChild(old);

    var mask = document.createElement('div');
    mask.id = 'ualChkPanel';
    mask.style.cssText =
      'position:fixed;inset:0;z-index:99999;background:rgba(0,0,0,.74);' +
      'display:flex;align-items:center;justify-content:center;padding:16px';

    var card = document.createElement('div');
    card.style.cssText =
      'width:100%;max-width:580px;max-height:80vh;background:#14181d;' +
      'border:1px solid rgba(255,255,255,.13);border-radius:16px;overflow:hidden;' +
      'display:flex;flex-direction:column;box-shadow:0 16px 48px rgba(0,0,0,.65)';

    var head = document.createElement('div');
    head.style.cssText =
      'padding:14px 16px;display:flex;justify-content:space-between;align-items:center;' +
      'border-bottom:1px solid rgba(255,255,255,.08);' +
      'font:600 15px -apple-system,system-ui,sans-serif;color:#e8ecef';
    var title = document.createElement('span');
    title.textContent = t('功能自检');
    var close = document.createElement('span');
    close.textContent = t('关闭');
    close.style.cssText = 'font:13px sans-serif;color:#6fb1ff;padding:4px 8px;cursor:pointer';
    close.onclick = function () { if (mask.parentNode) mask.parentNode.removeChild(mask); };
    head.appendChild(title);
    head.appendChild(close);

    /* 进度条 + 已用/剩余：长跑时唯一能让用户判断"还活着"的东西 */
    var prog = document.createElement('div');
    prog.style.cssText = 'padding:8px 16px 0;border-bottom:1px solid rgba(255,255,255,.05)';
    var track = document.createElement('div');
    track.style.cssText = 'height:4px;background:rgba(255,255,255,.08);border-radius:3px;overflow:hidden';
    var bar = document.createElement('div');
    bar.style.cssText = 'height:100%;width:0;background:linear-gradient(90deg,#3b82f6,#22d3ee);' +
      'transition:width .25s ease';
    track.appendChild(bar);
    var life = document.createElement('div');
    life.style.cssText = 'font:11px ui-monospace,SFMono-Regular,Menlo,monospace;color:#8b98a5;' +
      'padding:6px 0 8px';
    life.textContent = t('准备中…');
    prog.appendChild(track);
    prog.appendChild(life);

    var body = document.createElement('div');
    body.style.cssText =
      'padding:12px 14px 18px;overflow:auto;flex:1 1 auto;' +
      'font:12px ui-monospace,SFMono-Regular,Menlo,monospace;line-height:1.7;color:#c8d0d8';

    card.appendChild(head);
    card.appendChild(prog);
    card.appendChild(body);
    mask.appendChild(card);
    mask.onclick = function (e) { if (e.target === mask) { mask.parentNode.removeChild(mask); } };
    document.body.appendChild(mask);

    SC.mask = mask;
    SC.body = body;
    SC.bar = bar;
    SC.life = life;
    return card;
  }

  window.__selfCheckStart = function () {
    try {
      build();
      SC.startTs = Date.now();
      SC.last = 0;
      SC.total = 0;
      paint();
      var btn = document.getElementById('ualChkBtn');
      if (btn) btn.textContent = t('自检中…');
    } catch (e) {}
  };

  window.__selfCheckLine = function (line) {
    try {
      if (!SC.mask || !SC.mask.parentNode) {
        build();
        SC.startTs = Date.now() - 1000;
        SC.last = 0;
        SC.total = 0;
      }
      appendLine(line);
    } catch (e) {}
  };

  window.__selfCheckDone = function (text) {
    try {
      var btn = document.getElementById('ualChkBtn');
      if (btn) btn.textContent = t('自检');

      var live = SC.mask && SC.mask.parentNode;
      var lines = String(text || '').split('\n');
      if (!live) {
        build();
        SC.startTs = Date.now() - 1000;
        for (var i = 0; i < lines.length; i++) appendLine(lines[i]);
      } else {
        /* 实时流已经把行推完了；这里只补它没推到的尾巴（汇总/结论/导出） */
        var have = SC.body.childNodes.length;
        for (var j = Math.max(0, lines.length - 4); j < lines.length; j++) {
          if (lines[j] && lines[j].trim()) appendLine(lines[j]);
        }
        if (SC.total) { SC.last = SC.total; paint(); }
        void have;
      }

      /* 底部操作条：整份自检一键复制（贴 Release Notes / Issue 用），并给出报告路径 */
      var card = SC.mask && SC.mask.firstChild;
      if (card && !document.getElementById('ualChkFoot')) {
        var foot = document.createElement('div');
        foot.id = 'ualChkFoot';
        foot.style.cssText = 'padding:10px 14px;border-top:1px solid rgba(255,255,255,.08);' +
          'display:flex;gap:10px;align-items:center;flex-wrap:wrap';

        var copyBtn = document.createElement('button');
        copyBtn.textContent = t('复制全部');
        copyBtn.style.cssText = 'flex:0 0 auto;width:auto;font:600 13px -apple-system,system-ui,sans-serif;' +
          'color:#0d1117;background:#6fb1ff;border:0;border-radius:9px;padding:8px 16px;cursor:pointer';
        copyBtn.onclick = function () {
          var raw = String(text || '');
          var done = false;
          try {
            if (window.AppBridge && AppBridge.copyText) { AppBridge.copyText(raw); done = true; }
          } catch (e) {}
          if (!done) { try { navigator.clipboard.writeText(raw); done = true; } catch (e2) {} }
          copyBtn.textContent = done ? t('已复制') : t('复制失败');
          setTimeout(function () { copyBtn.textContent = t('复制全部'); }, 1600);
        };
        foot.appendChild(copyBtn);

        var p = '';
        try { if (window.AppBridge && AppBridge.selfCheckReportPath) p = String(AppBridge.selfCheckReportPath() || ''); } catch (e) {}
        if (p) {
          var tip = document.createElement('span');
          tip.style.cssText = 'flex:1 1 160px;font:11px ui-monospace,SFMono-Regular,Menlo,monospace;' +
            'color:#8b98a5;word-break:break-all';
          tip.textContent = t('完整报告: ') + p;
          foot.appendChild(tip);
        }
        card.appendChild(foot);
      }
    } catch (e) {
      alert(text || (t('面板渲染失败: ') + e));
    }
  };
})();
