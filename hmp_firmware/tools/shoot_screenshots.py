#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把模拟器 hmp_firmware/preview/index.html 的各页面截图到 docs/screenshots/（README 界面预览用）。

用法：
    python hmp_firmware/tools/shoot_screenshots.py [--chrome <chrome.exe 路径>]

说明：
  - 先给 index.html 注入一段「只保留 480×320 屏幕区域」的覆盖 CSS（隐藏右侧说明栏、去掉外壳圆角/内边距），
    再用无头 Chrome 以 2x 缩放截 960×640 PNG，画面即固件 480×320 的整数倍，直接放进 Markdown 表格即可。
  - 依赖：Google Chrome / Chromium + Python 标准库（无需 Pillow）。
  - 需要先运行 gen_preview.py 重建 preview/index.html，再运行本脚本。
"""
import argparse
import io
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
PREVIEW = os.path.join(ROOT, 'hmp_firmware', 'preview', 'index.html')
OUTDIR = os.path.join(ROOT, 'docs', 'screenshots')

# 只保留屏幕：页面 1:1 480×320，去掉外框与侧栏（与 index.html 模板的 .stage/.panel/.screen/.side/.cap 对应）
CSS = """<style>
html,body{padding:0!important;margin:0!important;background:#0A0F18!important;display:block!important;min-height:0!important;overflow:hidden!important}
.side,.cap{display:none!important}
.stage{gap:0!important}
.panel{width:480px!important;height:320px!important;padding:0!important;border-radius:0!important;background:#0A0F18!important}
.screen{border-radius:0!important}
</style>"""

# (输出文件名, 页面 id, 额外注入 JS；None 表示直接按 hash 打开页面)
SHOTS = [
    # 主界面
    ('home', 'home_page', None),
    ('scene', 'scene_page', None),
    ('light', 'light_page', None),
    ('light-detail', 'light_detail_page', None),
    ('curtain', 'curtain_page', None),
    ('curtain-detail', 'curtain_detail_page', None),
    ('climate', 'climate_detail_page', None),
    ('music', 'music_page', None),
    ('music-study', 'music_page', 'ST.mediaZone=1; applyMusicPlayer(); applyMusicZones();'),
    ('notify', 'notify_page', 'addNotify();'),
    # 设置 / 引导 / 启动
    ('settings', 'settings_page', None),
    ('settings-display', 'settings_display', None),
    ('settings-standby', 'settings_standby', None),
    ('settings-personal', 'settings_personal', None),
    ('settings-sound', 'settings_sound', None),
    ('settings-system', 'settings_system', None),
    ('settings-hardware', 'settings_hardware', None),
    ('provision', 'provision_page', None),
    ('boot', 'boot_page', None),
    # 待机三种样式（环境 / 时钟 / 背景图）
    ('standby-env', 'env_page', 'ST.set.standbyStyle=0; applySettings(); showPage("env_page");'),
    ('standby-clock', 'env_page', 'ST.set.standbyStyle=1; applySettings(); showPage("env_page");'),
    ('standby-wallpaper', 'env_page', 'ST.set.standbyStyle=2; applySettings(); showPage("env_page");'),
]

CANDIDATES = [
    r'C:\Program Files\Google\Chrome\Application\chrome.exe',
    r'C:\Program Files (x86)\Google\Chrome\Application\chrome.exe',
    r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
    r'C:\Program Files\Microsoft\Edge\Application\msedge.exe',
    'google-chrome', 'chromium', 'chromium-browser',
]


def find_chrome(explicit=None):
    if explicit:
        if os.path.exists(explicit) or shutil.which(explicit):
            return explicit
        sys.exit('找不到指定的 Chrome：%s' % explicit)
    env = os.environ.get('CHROME')
    if env and (os.path.exists(env) or shutil.which(env)):
        return env
    for c in CANDIDATES:
        if os.path.exists(c) or shutil.which(c):
            return c
    sys.exit('找不到 Chrome/Chromium，请用 --chrome 指定路径，或设置环境变量 CHROME')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--chrome', default=None, help='Chrome/Chromium 可执行文件路径')
    args = ap.parse_args()

    if not os.path.exists(PREVIEW):
        sys.exit('缺少 %s，请先运行 python hmp_firmware/tools/gen_preview.py' % PREVIEW)
    chrome = find_chrome(args.chrome)
    os.makedirs(OUTDIR, exist_ok=True)

    base = io.open(PREVIEW, encoding='utf-8').read().replace('</head>', CSS + '\n</head>')
    tmp = tempfile.mkdtemp(prefix='hmp_shots_')
    try:
        def fpath(fn):
            return 'file:///' + os.path.join(tmp, fn).replace('\\', '/').replace(' ', '%20')
        # 无注入的页面共用一份覆盖样式副本；带注入 JS 的页面各自一份副本
        io.open(os.path.join(tmp, 'base.html'), 'w', encoding='utf-8', newline='\n').write(base)
        pages = {}   # 注入 JS 字符串 -> 临时 HTML 文件名
        for name, page, js in SHOTS:
            if js is None:
                url = fpath('base.html') + '#' + page
            else:
                if js not in pages:
                    fn = 'p%d.html' % len(pages)
                    pages[js] = fn
                    html = base.replace('</body>', '<script>setTimeout(function(){ %s },120);</script></body>' % js)
                    io.open(os.path.join(tmp, fn), 'w', encoding='utf-8', newline='\n').write(html)
                url = fpath(pages[js]) + '#' + page
            out = os.path.join(OUTDIR, name + '.png')
            subprocess.run([chrome, '--headless=new', '--disable-gpu', '--hide-scrollbars',
                            '--force-device-scale-factor=2', '--window-size=480,320',
                            '--virtual-time-budget=3500', '--screenshot=' + out, url],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=90)
            if not os.path.exists(out):
                sys.exit('截图失败：%s' % name)
            print('SHOT %-20s <- #%s%s' % (name + '.png', page, '' if js is None else ' (+js)'))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print('OK %d 张 -> %s' % (len(SHOTS), os.path.relpath(OUTDIR, ROOT)))


if __name__ == '__main__':
    main()
