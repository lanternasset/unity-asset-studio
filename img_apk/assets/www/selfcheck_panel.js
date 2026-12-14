/* 自检结果面板：把 selfcheck.py 的纯文本渲染成可滚动卡片（中英双语） */
(function () {
  if (window.__selfCheckDone) return;

  var T = {
    '运行时自检': 'Runtime self-check',
    '关闭': 'Close',
    '自检': 'Self-check',
    '无输出': 'No output',
    '复制全部': 'Copy all',
    '已复制': 'Copied',
    '复制失败': 'Copy failed',
    '完整报告: ': 'Full report: ',
    '面板渲染失败: ': 'Panel render failed: '
  };

  function lang() {
    try {
      var q = (location.search.match(/[?&]lang=(en|zh)/) || [])[1];
      if (q === 'en' || q === 'zh') return q;
    } catch (e) {}
    // 与主页面同源：语言存在 SharedPreferences 里，localStorage 只是备份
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

  /* 自检正文里少量固定中文行 → 英文 */
  function trLine(line) {
    if (!EN) return line;
    var m;
    if ((m = line.match(/^汇总: *(.*)$/))) return 'Summary: ' + m[1];
    if (/^结论: *全部关键项通过/.test(line)) return 'Verdict: all key checks passed — export / video / audio decode ready';
    if ((m = line.match(/^结论: *有 *(\d+) *项失败/))) return 'Verdict: ' + m[1] + ' check(s) failed, see [FAIL] above';
    return line
      .replace(/^\[PASS\] 输出目录可写/, '[PASS] output dir writable')
      .replace(/^\[PASS\] 写读 PNG/, '[PASS] write/read PNG')
      .replace(/^\[PASS\] 原生解码就绪/, '[PASS] native decoder ready')
      .replace(/^\[PASS\] 压缩纹理解出/, '[PASS] compressed texture decoded')
      .replace(/^\[PASS\] 转视频/, '[PASS] video encode')
      .replace(/^\[PASS\] 运行/, '[PASS] run')
      .replace(/^\[PASS\] 启动耗时/, '[PASS] startup time')
      .replace(/^\[SKIP\] 启动耗时/, '[SKIP] startup time')
      .replace(/^\[PASS\] vgmstream CLI/, '[PASS] vgmstream CLI')
      .replace(/^\[PASS\] vgmstream 解码/, '[PASS] vgmstream decode')
      .replace(/^\[PASS\] 贴图关联/, '[PASS] texture linking')
      .replace(/^\[FAIL\] 贴图关联/, '[FAIL] texture linking')
      .replace(/^\[PASS\] 产物体检/, '[PASS] artifact check')
      .replace(/^\[FAIL\] 产物体检/, '[FAIL] artifact check')
      .replace(/^\[PASS\] 贴图限流/, '[PASS] texture downscale')
      .replace(/^\[FAIL\] 贴图限流/, '[FAIL] texture downscale')
      .replace(/^\[PASS\] 日志折叠/, '[PASS] log folding')
      .replace(/^\[FAIL\] 日志折叠/, '[FAIL] log folding')
      .replace(/^\[INFO\] 报告已导出/, '[INFO] report exported');
  }
  function colorOf(line) {
    if (line.indexOf('[PASS]') === 0) return '#4ade80';
    if (line.indexOf('[FAIL]') === 0) return '#f87171';
    if (line.indexOf('[SKIP]') === 0) return '#fbbf24';
    if (line.indexOf('[INFO]') === 0) return '#8b98a5';
    if (/^(汇总|Summary)/.test(line)) return '#ffffff';
    if (/^(结论|Verdict)/.test(line)) return '#8fd6ff';
    if (line.indexOf('===') === 0) return '#3a4450';
    return '#c8d0d8';
  }

  window.__selfCheckDone = function (text) {
    try {
      var btn = document.getElementById('ualChkBtn');
      if (btn) btn.textContent = t('自检');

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
      title.textContent = t('运行时自检');
      var close = document.createElement('span');
      close.textContent = t('关闭');
      close.style.cssText = 'font:13px sans-serif;color:#6fb1ff;padding:4px 8px;cursor:pointer';
      close.onclick = function () { if (mask.parentNode) mask.parentNode.removeChild(mask); };
      head.appendChild(title);
      head.appendChild(close);

      var body = document.createElement('div');
      body.style.cssText =
        'padding:12px 14px 18px;overflow:auto;' +
        'font:12px ui-monospace,SFMono-Regular,Menlo,monospace;line-height:1.7;color:#c8d0d8';

      var lines = String(text || '').split('\n');
      var html = '';
      for (var i = 0; i < lines.length; i++) {
        var line = lines[i].replace(/\r$/, '');
        if (!line.trim()) { html += '<div style="height:7px"></div>'; continue; }
        line = trLine(line);
        var strong = /^(汇总|Summary|结论|Verdict)/.test(line);
        html += '<div style="color:' + colorOf(line) + ';white-space:pre-wrap;word-break:break-all;' +
          (strong ? 'font-weight:600;' : '') + '">' + esc(line) + '</div>';
      }
      body.innerHTML = html || '<div style="color:#8b98a5">' + esc(t('无输出')) + '</div>';

      card.appendChild(head);
      card.appendChild(body);

      /* 底部操作条：整份自检一键复制（贴 Release Notes / Issue 用），并给出报告路径 */
      var foot = document.createElement('div');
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
      mask.appendChild(card);
      mask.onclick = function (e) { if (e.target === mask) { mask.parentNode.removeChild(mask); } };
      document.body.appendChild(mask);
    } catch (e) {
      alert(text || (t('面板渲染失败: ') + e));
    }
  };
})();
