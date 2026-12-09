# -*- coding: utf-8 -*-
"""把中文导航条 + 按面过滤 + 相机姿态注入 splat-transform 生成的 viewer HTML。

用法: python3 inject_nav.py <base.html> <out.html>

做的事：
1. 内嵌 settings：初始相机改为正面起步；每个锚点相机 target 精确对准锚点、
   距离拉近并微俯视，让点击后锚点在画面中央、近距离观琴。
2. 自动旋转方向改为递增：正面 -> +x 侧面 -> 背面。
3. 暴露 window.__pipaHandle 供验证。
4. 注入右侧导航（顺序：正面 -> 侧面 -> 背面）与按面过滤 CSS。
5. 文字框仍贴热点浮动（跟随热点那一侧），但每个部位单独指定侧别、竖直对齐、
   间距与宽度，让它尽量落在琴身外的黑底上。
"""
import sys, json, re, math

src = sys.argv[1] if len(sys.argv) > 1 else 'viewer-11-base.html'
dst = sys.argv[2] if len(sys.argv) > 2 else 'viewer-11.html'
s = open(src, encoding='utf-8').read()

# ---------- 1) 内嵌 settings 相机 ----------
m = re.search(r'(<script type="application/json" id="sse-bootstrap">)(.*?)(</script>)', s, re.S)
assert m, 'sse-bootstrap not found'
data = json.loads(m.group(2))
settings = data['settings']

# 锚点顺序 = 显示编号：正面 1-7，琴腹 8，背面 9-11。
# 按 extras.key 排序而不是按下标改，保证对旧顺序的 HTML 重跑也能收敛。
ORDER = ['head', 'pegs_f', 'nut', 'xiang', 'pin', 'soundboard', 'bridge',
         'body', 'pegs_b', 'phoenix', 'back']
settings['annotations'].sort(key=lambda a: ORDER.index(a['extras']['key']))

settings['cameras'] = [{'initial': {
    # 起始停在左前方 3/4 正面（startAngle=-60°）：品柱可见但琴身偏斜，
    # 自动旋转角度递增，前几秒把正面逐渐转正给观众看，再继续转到侧面背面。
    # 不要改回 [0,0.55,7.2]——那是正面正对起步，转起来像正面跑掉。
    'position': [-4.7077, 0.118, 2.368],
    'target': [0.0, -0.17, -0.35],
    'fov': 40
}}]
DIST, LIFT, FOV = 4.6, 0.32, 32
# 面板(数组下标5)/琴腹(7)/背板(10) 保留中景，其余 8 处等比拉近 2 倍。
KEEP_WIDE = {5, 7, 10}
# 下面 POSITION_TWEAK 会把这两处锚点在琴面上微移一段；相机必须按微移前的原始
# 位置来构图，否则对已打过补丁的文件重跑会二次偏移（幂等）。
BASE_POS = {0: [-0.038, 1.36, -0.1], 6: [-0.35, -1.7, -0.1]}
for i, a in enumerate(settings['annotations']):
    dist, lift = (DIST, LIFT) if i in KEEP_WIDE else (DIST / 2, LIFT / 2)
    p = BASE_POS.get(i, a['position'])
    face = a['extras']['face']
    if face == 'front':
        campos = [p[0], p[1] + lift, p[2] + dist]
    elif face == 'back':
        campos = [p[0], p[1] + lift, p[2] - dist]
    else:  # side
        campos = [p[0] + dist, p[1] + lift, p[2]]
    a['camera']['initial'] = {'position': campos, 'target': list(p), 'fov': FOV}

# 锚点位置微调：只改 position、相机保持上面按原位置算好的构图，
# 否则热点与相机同移会互相抵消、琴身也会跟着跑偏。索引：0 琴头、6 覆手。
POSITION_TWEAK = {0: [-0.045, 1.31, -0.1], 6: [-0.29, -1.7, -0.1]}
for i, pos in POSITION_TWEAK.items():
    settings['annotations'][i]['position'] = pos

new_json = json.dumps(data, ensure_ascii=False, separators=(',', ':'))
s = s[:m.start(2)] + new_json + s[m.end(2):]

# ---------- 1b) 缩短锚点飞行时长 ----------
# 原版 1.2-2.4s；飞行期间 3DGS 每帧全量重投影排序，手机上会打满 GPU/CPU，
# 音频回调抢不到时间片，背景音乐就卡住。把上限压到 1.5s、下限 0.9s，
# 卡顿窗口减半，同时保留"看得出在转过去"的观感。
for old, new in [
    ('ANNOTATION_MIN_DURATION = 1.2', 'ANNOTATION_MIN_DURATION = 0.9'),
    ('ANNOTATION_MAX_DURATION = 2.4', 'ANNOTATION_MAX_DURATION = 1.5'),
]:
    s = s.replace(old, new, 1)

# ---------- 2) 旋转方向递增 ----------
for old, new in [
    ('const angle = startAngle - (i / keys) * Math.PI * 2;',
     'const angle = startAngle + (i / keys) * Math.PI * 2;'),
]:
    if old in s:
        s = s.replace(old, new, 1)
        break
else:
    if 'const angle = startAngle + (i / keys) * Math.PI * 2;' not in s:
        print('WARN: rotate line not found')

# ---------- 3) 文字框位置：按部位指定侧别/竖直对齐/间距/宽度 ----------
# 文字框仍然贴热点浮动（箭头指向热点），只是每个部位单独安排：
#   s: left/right  文字框在热点哪一侧
#   v: above/below/center  文字框落在热点上方、下方还是垂直居中
#   g: 与热点的间距 px
#   w: 个别特写部位（品/面板/覆手/凤凰台）单独收窄，少压木纹
# 数值是在 530x540 卡片比例下逐部位截图、按琴身剪影算遮挡面积选出来的；
# 竖屏（390 宽）复核过，品/面板/覆手/凤凰台 是琴面或木纹特写，无法完全避开。
TB = {
    1:  ('right', 'above', 140, '38vw', -60),  # 琴头：按红框移到热点右上、正文区上沿
    2:  ('left',  'above', 30,  ''),      # 弦轴（正）
    3:  ('right', 'below', 30,  '26vw'),  # 山口
    4:  ('right', 'below', 31,  '32vw', -28), # 相：按红框移到热点下方，32vw 加宽且仍留在热点右侧
    5:  ('right', 'below', 6,   '26vw', 11),  # 品：按红框移到热点下方
    6:  ('right', 'below', 46,  '30vw', -10),  # 面板：移到锚点6右侧、热点下方
    7:  ('left',  'below', 60,  '29vw'),  # 覆手
    8:  ('right', 'below', 36,  '26vw', 11),  # 琴腹：按红框移到热点下方右侧
    9:  ('right', 'below', 124, '27vw', -46), # 弦轴（背）：按红框移到热点下方、黑底区
    10: ('left',  'above', -19, '32vw', -22), # 凤凰台：按红框移到热点左上黑底
    11: ('right', 'below', 23,  '26vw', 13),  # 背板：按红框移到热点右侧偏下、导航左侧
}
parts = []
for k in sorted(TB):
    side, valign, gap, width = TB[k][:4]
    dx = TB[k][4] if len(TB[k]) > 4 else 0
    extra = ',"w":"%s"' % width if width else ''
    if dx: extra += ',"x":%d' % dx
    parts.append('"%d":{"s":"%s","v":"%s","g":%d%s}' % (k, side, valign, gap, extra))
tb_script = '<script>window.__PIPA_TB={' + ','.join(parts) + '};</script>'
tb_re = re.compile(r'<script>window\.__PIPA_TB=\{.*?\};</script>', re.S)
if tb_re.search(s):
    s = tb_re.sub(tb_script, s, count=1)
else:
    s = s.replace('<body>', '<body>' + tb_script, 1)

# 文字框定位：整段重写，幂等（原版、已打过的都能匹配）
# 顺序要紧：先按部位换宽度，再量 tw/th，否则判"这一侧放不放得下"用的是上一个部位的宽度。
FINAL_BLOCK = '''        const margin = 8;
        const arrowOffset = 16;
        // 先按部位定文字框宽度，再量尺寸——否则这里量到的是上一个部位留下的宽度，
        // 会让"这一侧放不放得下"的判断失准，把框甩到另一边。
        var __cfg = (ctx.activeAnnotation && window.__PIPA_TB) ? window.__PIPA_TB[ctx.activeAnnotation.label] : null;
        if (__cfg && __cfg.w) { tooltip.style.setProperty('max-width', __cfg.w, 'important'); }
        else { tooltip.style.removeProperty('max-width'); }
        const tw = tooltip.offsetWidth;
        const th = tooltip.offsetHeight;
        // Beside the hotspot on the side it is already on: switching sides jumps the box
        // across the hotspot, so do it only when the preferred side cannot hold the box.
        const onRight = screenPos.x + arrowOffset;
        const onLeft = screenPos.x - arrowOffset - tw;
        let flipped = tooltip.classList.contains('sse-arrow-left');
        // 每个部位的文字框位置：侧别 + 相对热点的竖直对齐，让框尽量落在琴身外的黑底上。
        if (__cfg) { flipped = (__cfg.s === 'left'); }
        // 竖直位置先定下来，右边界要看它和导航条在竖直方向是否重叠。
        var __gap = (__cfg && __cfg.g != null) ? __cfg.g : 30;
        let top = screenPos.y - th / 2;
        if (__cfg && __cfg.v === 'above') { top = screenPos.y - th - __gap; }
        else if (__cfg && __cfg.v === 'below') { top = screenPos.y + __gap; }
        // 右侧竖排导航只占中间一段；框在它上方或下方时可以用满整屏宽度。
        var rightLimit = vw - margin;
        var navEl = document.getElementById('pipa-nav');
        if (navEl) {
            var nr = navEl.getBoundingClientRect();
            if (top < nr.bottom + 6 && top + th > nr.top - 6) {
                // 按导航条实际左边收界，而不是固定 62px：不同屏宽下留白不同，
                // 固定值会把「品」这类贴右侧的框误翻到左边。
                rightLimit = Math.max(margin, nr.left - margin);
            }
        }
        // 个别部位把文字框沿水平方向再挪开一点，让框正好落在想要的位置。
        // 偏移必须在判侧之前算进去，否则「相」这类带负偏移的框会被误翻到左边。
        const __x = (__cfg && __cfg.x) ? __cfg.x : 0;
        const onRightAdj = onRight + __x;
        const onLeftAdj = onLeft + __x;
        // 这一侧放不下（或会被导航压住）就翻到另一侧
        if (flipped ? onLeftAdj < margin && onRightAdj + tw <= rightLimit : onRightAdj + tw > rightLimit) {
            flipped = !flipped;
        }
        let left = flipped ? onLeftAdj : onRightAdj;
'''
block_re = re.compile(
    r'(?m)^[ \t]*const margin = 8;[ \t]*\n'
    r'[ \t]*const arrowOffset = \d+;[ \t]*\n'
    r'[\s\S]*?'
    r'(?:\n(?=[ \t]*// Clamp horizontal))')
if block_re.search(s):
    s = block_re.sub(lambda _m: FINAL_BLOCK, s, count=1)
else:
    print('WARN: tooltip positioning block not found')

# 左边界按 rightLimit 收，别压到导航
s = re.sub(r'left = Math\.max\(margin, Math\.min\(left, (?:vw - tw - margin|Math\.max\(margin, rightLimit - tw\))\)\);',
           'left = Math.max(margin, Math.min(left, Math.max(margin, rightLimit - tw)));', s, count=1)

# 箭头竖直 clamp 放宽，上/下方的框箭头仍能指向热点
s = s.replace('const arrowY = Math.max(16, Math.min(screenPos.y - top, th - 16));',
              'const arrowY = Math.max(12, Math.min(screenPos.y - top, th - 12));', 1)

# ---------- 4) 暴露 handle + 就绪信号 ----------
# 页面自己加载完就报就绪，原生据此撤掉加载遮罩、放出关闭按钮。
# 只做这一件事：加载期的预热、后台预加载、冻结帧循环都试过，没在真机上解决
# 首个锚点的顿挫，全部撤掉了，这里保持干净。
ready_block = '''window.__pipaReady = false;
            createViewer({ container: document.body, settings, ...options }).then(function (h) {
                window.__pipaHandle = h;
                window.__pipaReady = !!h.state.loaded;
                if (window.__pipaReady) window.__pipaReadyAt = performance.now();
                h.events.on('loaded:changed', function (v) {
                    window.__pipaReady = !!v;
                    if (v) window.__pipaReadyAt = performance.now();
                });
            }).catch(function () { window.__pipaReady = true; });'''

# 旧版注入过一段带预热的就绪块（IIFE 形式），现在整段换成上面这个简单版本。
# 正则只匹配 IIFE 那一种形态，所以这段替换本身是幂等的。
old_warm_re = re.compile(
    r'window\.__pipaReady = false;\s*\(function \(\) \{.*?\}\)\(\);', re.S)
if old_warm_re.search(s):
    s = old_warm_re.sub(lambda _: ready_block, s, count=1)
elif 'window.__pipaHandle = createViewer({ container: document.body, settings, ...options });' in s:
    s = s.replace(
        'window.__pipaHandle = createViewer({ container: document.body, settings, ...options });',
        ready_block, 1)
elif 'window.__pipaReady = false;' not in s:
    s = re.sub(
        r'(?<!createViewer\(\{ container: document\.body, settings, \.\.\.options \}\)\.then)createViewer\(\{ container: document\.body, settings, \.\.\.options \}\);',
        ready_block, s, count=1)

# ---------- 4b) 复位到首次进入的样子 ----------
# 重开观琴页时清掉上次的选中态、让相机回到自转轨道起点，自转从头开始。
# 页面每次都是新加载，这条主要是兜底：万一同一页被复用，也能回到初始状态。
reset_block = '''<script>
(function () {
    function bind() {
        var h = window.__pipaHandle;
        if (!h) return false;
        window.__pipaResetToStart = function () {
            try {
                h.state.selectedAnnotation = null;
                h.seek(0);
            } catch (e) {}
            try {
                // 导航栏的高亮和朝向筛选是注入脚本自己管的，一并清回初始状态。
                if (window.__pipaNavReset) window.__pipaNavReset();
            } catch (e) {}
        };
        return true;
    }
    if (!bind()) {
        var t = setInterval(function () { if (bind()) clearInterval(t); }, 100);
    }
})();
</script>'''
reset_re = re.compile(r'<script>\s*\(function \(\) \{\s*function bind\(\).*?</script>', re.S)
if reset_re.search(s):
    s = reset_re.sub(reset_block, s, count=1)
else:
    s = s.replace('</body>', reset_block + '</body>', 1)

# ---------- 5) CSS ----------
css_re = re.compile(r'<style id="pipa-ui-clean">.*?</style>', re.S)
css = '''<style id="pipa-ui-clean">
.sse-timelineContainer,.sse-controlsWrap,.sse-controlsHint,.sse-buttonsContainer,.sse-annotationNav{display:none !important}
/* 按面过滤：viewer 每帧重建热点并写 inline display，必须用 !important 压制 */
.sse-viewer .sse-annotations > .sse-annotation{max-width:min(280px,40vw) !important}
.sse-annotation-hotspots.ff-front .sse-annotation-hotspot:nth-child(n+8){display:none !important}
.sse-annotation-hotspots.ff-back .sse-annotation-hotspot:nth-child(-n+8){display:none !important}
.sse-annotation-hotspots.ff-side .sse-annotation-hotspot:nth-child(-n+7),
.sse-annotation-hotspots.ff-side .sse-annotation-hotspot:nth-child(n+9){display:none !important}
#pipa-nav{position:fixed;right:8px;top:50%;transform:translateY(-50%);z-index:10000;display:flex;flex-direction:column;gap:6px;font-family:-apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif}
#pipa-nav .row{display:flex;flex-direction:column;gap:4px;align-items:flex-end}
#pipa-nav .lbl{font-size:10px;color:#999;text-align:right;margin-right:2px}
#pipa-nav button{appearance:none;border:1px solid rgba(255,255,255,.28);background:rgba(12,12,12,.78);color:#fff;font-size:10.5px;line-height:1;padding:5px 7px;border-radius:12px;cursor:pointer;white-space:nowrap;min-width:46px}
#pipa-nav button.on{background:#b3402f;border-color:#d9614e}
</style>'''
if css_re.search(s):
    s = css_re.sub(css, s, count=1)
else:
    s = s.replace('</head>', css + '</head>', 1)

# ---------- 6) 导航条（正面 -> 侧面 -> 背面） ----------
rows = [
    ('正面', [('琴头',0),('弦轴',1),('山口',2),('相',3),('品',4),('面板',5),('覆手',6)], 'front'),
    ('侧面', [('琴腹',7)], 'side'),
    ('背面', [('弦轴',8),('凤凰台',9),('背板',10)], 'back'),
]
nav = '<div id="pipa-nav">'
for label, items, face in rows:
    nav += f'<div class="row" data-face="{face}"><span class="lbl">{label}</span>'
    for name, idx in items:
        nav += f'<button type="button" data-i="{idx}" data-face="{face}">{name}</button>'
    nav += '</div>'
nav += '</div>\n'
nav_re = re.compile(r'<div id="pipa-nav">.*?</div></div>\s*\n', re.S)
if nav_re.search(s):
    s = nav_re.sub(nav, s, count=1)
else:
    s = s.replace('<body>', '<body>' + nav, 1)

# ---------- 7) 交互 JS ----------
js = '''<script>
(function(){
  var faces=['front','front','front','front','front','front','front','side','back','back','back'];
  var cur='front', yaw=0, dragging=false, lastX=0;
  var bs=document.querySelectorAll('#pipa-nav button');
  var rows=[].slice.call(document.querySelectorAll('#pipa-nav .row'));
  function curFace(){var a=Math.abs(yaw);return a<0.96?'front':(a<2.18?'side':'back');}
  function apply(){
    var box=document.querySelector('.sse-annotation-hotspots');
    if(box){box.classList.remove('ff-front','ff-back','ff-side');box.classList.add('ff-'+cur);}
    rows.forEach(function(r){r.style.opacity=r.getAttribute('data-face')===cur?'1':'0.42';});
  }
  setInterval(apply,100);
  function down(x){dragging=true;lastX=x;}
  function move(x){if(dragging){yaw+=4*(x-lastX)/innerWidth;lastX=x;var f=curFace();if(f!==cur){cur=f;apply();}}}
  function up(){dragging=false;}
  var cv=document.querySelector('canvas');
  if(cv){
    cv.addEventListener('mousedown',function(e){down(e.clientX)});
    window.addEventListener('mousemove',function(e){move(e.clientX)});
    window.addEventListener('mouseup',up);
    cv.addEventListener('touchstart',function(e){down(e.touches[0].clientX)},{passive:true});
    window.addEventListener('touchmove',function(e){move(e.touches[0].clientX)},{passive:true});
    window.addEventListener('touchend',up);
  }
  bs.forEach(function(b){b.addEventListener('click',function(){
    var face=b.getAttribute('data-face');
    var idx=+b.getAttribute('data-i');
    var hs=document.querySelectorAll('.sse-annotation-hotspot');
    if(hs[idx]){
      hs[idx].style.setProperty('display','flex','important');
      hs[idx].click();
      yaw=face==='front'?0:(face==='side'?1.6:Math.PI);
      cur=face;
      bs.forEach(function(x){x.classList.remove('on')});b.classList.add('on');
      apply();
    }
  });});
  // 复位：重新进入 3D 页时把导航高亮和朝向筛选清回初始状态，
  // 否则上一次点过的那个按钮还留着红底，看着像是有选中。
  window.__pipaNavReset = function(){
    yaw=0; cur='front';
    bs.forEach(function(x){x.classList.remove('on')});
    apply();
  };
  // 验证接口：createViewer 是异步的，handle 要等 Promise resolve；
  // 渲染完成信号统一读 __pipaReady，别读 Promise 上的 state。
  window.__pipaState=function(){return {yaw:yaw,cur:cur,
    handle:!!window.__pipaHandle,
    loaded:window.__pipaReady === true,
    readyAt:window.__pipaReadyAt || null};};
})();
</script>'''
js_re = re.compile(r'<script>\s*\(function\(\)\{\s*var faces=\[.*?\}\)\(\);\s*</script>', re.S)
if js_re.search(s):
    s = js_re.sub(js, s, count=1)
else:
    s = s.replace('</body>', js + '</body>', 1)

open(dst, 'w', encoding='utf-8').write(s)
print('written', dst, len(s))
