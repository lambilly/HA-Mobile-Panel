# -*- coding: utf-8 -*-
"""HMP 2.0：从 1.0 基线 ui_ha_home_portal/*.yaml 生成 preview/index.html（参照 HCP 的 1:1 浏览器 UI 模拟器）

用法：
    python hmp_firmware/tools/gen_preview.py
    python hmp_firmware/tools/gen_preview.py --ui "D:/HA Home Portal/ui_ha_home_portal" --fonts "D:/HA Home Portal/fonts"

做三件事：
1. 解析各 page_*.yaml 的 LVGL 控件树（位置/尺寸/对齐/颜色/字体/文字/图标/点击事件）；
2. 解析 fonts.yaml（字号 + 是否 MDI 图标字库）与 page_light.yaml 的房间灯格表；
3. 套用 tools/preview_template.html 模板（含 2.0 升级层 PAGE_V2），内嵌 MDI + NotoSansSC 子集字体，输出 preview/index.html。

基线目录默认优先 hmp_firmware/ 内部，不存在时回退到 1.0 基线 D:/HA Home Portal/。
"""
import argparse
import base64
import io
import json
import os
import re
import tempfile

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PREVIEW = os.path.join(ROOT, 'preview')
TEMPLATE = os.path.join(ROOT, 'tools', 'preview_template.html')
OUT = os.path.join(PREVIEW, 'index.html')
LEGACY_1X_BASE = 'D:/HA Home Portal'
CURTAIN_ASSETS = os.path.join(ROOT, 'assets', 'curtain')
SETTINGS_ASSETS = os.path.join(ROOT, 'assets', 'settings')
IMAGE_NAMES = ['bg_starry', 'cab_cloth_open', 'cab_cloth_closed', 'cab_blind_open', 'cab_blind_closed',
               'bg_mountain', 'bg_aurora', 'bg_ocean', 'bg_night', 'bg_dawn', 'icon_ha']

PAGE_FILES = [
    'page_home.yaml', 'page_scene.yaml', 'page_light.yaml', 'page_curtain.yaml',
    'page_climate.yaml', 'page_music_menu.yaml', 'page_music.yaml', 'page_audio.yaml',
    'page_overview.yaml', 'page_dashboard.yaml', 'page_network.yaml', 'page_system.yaml',
    'page_notify.yaml',
]
PAGE_TITLES = {
    'home_page': '首页',
    'scene_page': '场景',
    'light_page': '灯光',
    'light_detail_page': '灯光 · 房间',
    'curtain_page': '窗帘',
    'curtain_detail_page': '窗帘 · 控制',
    'climate_page': '空调',
    'climate_detail_page': '空调 · 控制',
    'music_menu_page': '音乐菜单',
    'music_page': '客厅音乐',
    'audio_page': '书房音响',
    'overview_page': '概览',
    'dashboard_page': '概览 · 家居动态',
    'network_page': '概览 · 网络动态',
    'system_page': '概览 · 系统信息',
    'notify_page': '概览 · 通知',
}

# 只读跳过的脚本/刷新调用
SKIP_SCRIPTS = {'hmp_curtain_state_refresh', 'hmp_notify_refresh', 'hmp_ac_fan_refresh',
                'hmp_balcony_refresh'}


class Loader(yaml.SafeLoader):
    pass


def _tag_ctor(loader, node):
    return 'TAG:' + str(loader.construct_scalar(node))


for tag in ('!include', '!secret', '!lambda', '!include_dir_merge_list',
            '!include_dir_list', '!include_dir_merge_named', '!env_var'):
    Loader.add_constructor(tag, _tag_ctor)


def color(v):
    if isinstance(v, int):
        return '#%06X' % v
    s = str(v).strip()
    if s.lower().startswith('0x'):
        return '#' + s[2:].upper().zfill(6)
    return s


def opa(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    if s.lower() == 'cover':
        return 1.0
    if s.lower() == 'transp':
        return 0.0
    if s.endswith('%'):
        try:
            return round(float(s[:-1]) / 100.0, 3)
        except ValueError:
            pass
    return None


def parse_exec(v, acts):
    """script.execute → 预览动作"""
    if isinstance(v, str):
        sid = v
        if sid == 'hmp_home_tap':
            acts.append({'go': 'light_page'})
        elif sid == 'hmp_audio_power':
            acts.append({'ev': 'audio_power'})
        elif sid in SKIP_SCRIPTS:
            pass
        else:
            acts.append({'ev': 'script', 'id': sid})
        return
    if isinstance(v, dict):
        sid = v.get('id')
        if sid == 'hmp_set':
            acts.append({'ev': 'set', 'entity': v.get('entity'), 'service': v.get('service')})
        elif sid == 'hmp_media_adjust':
            acts.append({'ev': 'vol', 'which': 'music', 'delta': v.get('delta')})
        elif sid == 'hmp_audio_adjust':
            acts.append({'ev': 'vol', 'which': 'audio', 'delta': v.get('delta')})
        elif sid == 'hmp_room_tap':
            acts.append({'ev': 'room', 'room': v.get('room')})
        elif sid == 'hmp_climate_adjust':
            acts.append({'ev': 'temp', 'delta': v.get('delta')})
        elif sid == 'hmp_light_toggle_cell':
            acts.append({'ev': 'cell', 'cell': v.get('cell')})
        elif sid in SKIP_SCRIPTS:
            pass
        else:
            acts.append({'ev': 'script', 'id': sid})


def parse_lambda_blob(blob, acts):
    """从裸 lambda / mqtt.publish payload 文本识别空调、窗帘、通知等按钮语义"""
    m = re.search(r'hmp_curtain_cmd\)\s*=\s*"(\w+)"', blob)
    if m:
        acts.append({'ev': 'curtain_cmd', 'cmd': m.group(1)})
    m = re.search(r'hmp_target_name\)\s*=\s*"([^"]+)"', blob)
    if m:
        acts.append({'ev': 'target', 'name': m.group(1)})
    if 'climate/turn_off' in blob:
        acts.append({'ev': 'mode', 'mode': 'off'})
    elif 'set_hvac_mode' in blob:
        for md in ('cool', 'heat', 'off'):
            if ('\\"%s\\"' % md) in blob:
                acts.append({'ev': 'mode', 'mode': md})
                break
    if 'set_fan_mode' in blob:
        acts.append({'ev': 'fan'})
    if 'prompt_tone' in blob:
        acts.append({'ev': 'beep'})
    if 'screen_display_alternate' in blob:
        acts.append({'ev': 'disp'})
    if 'ns_notify::clear_all' in blob:
        acts.append({'ev': 'notify', 'op': 'clear'})
    elif 'ns_notify::view++' in blob:
        acts.append({'ev': 'notify', 'op': 'older'})
    elif 'ns_notify::view--' in blob:
        acts.append({'ev': 'notify', 'op': 'newer'})


def parse_actions(spec):
    acts = []
    for key in ('on_click', 'on_press'):
        lst = spec.get(key)
        if isinstance(lst, dict):
            lst = [lst]
        if not isinstance(lst, list):
            continue
        for item in lst:
            if not isinstance(item, dict):
                continue
            if 'lvgl.page.show' in item:
                acts.append({'go': str(item['lvgl.page.show'])})
            elif 'script.execute' in item:
                parse_exec(item['script.execute'], acts)
            else:
                blob = ''
                if isinstance(item.get('lambda'), str):
                    blob += item['lambda']
                pub = item.get('mqtt.publish')
                if isinstance(pub, dict):
                    blob += str(pub.get('payload', ''))
                if blob:
                    parse_lambda_blob(blob, acts)
    return acts


def parse_node(w):
    if not isinstance(w, dict) or len(w) != 1:
        return None
    typ, spec = next(iter(w.items()))
    if typ not in ('label', 'obj', 'button', 'container'):
        return None
    if not isinstance(spec, dict):
        return None
    n = {'t': 'container' if typ == 'container' else typ}
    if 'id' in spec:
        n['id'] = str(spec['id'])
    if 'text' in spec:
        n['text'] = str(spec['text'])
    for src, dst in (('x', 'x'), ('y', 'y'), ('width', 'w'), ('height', 'h'),
                     ('text_font', 'font')):
        if src in spec and spec[src] is not None:
            n[dst] = spec[src]
    if 'align' in spec:
        n['align'] = str(spec['align']).upper()
    if 'text_align' in spec:
        n['ta'] = str(spec['text_align']).upper()
    if 'long_mode' in spec:
        n['lm'] = str(spec['long_mode']).upper()
    if spec.get('recolor'):
        n['recolor'] = 1
    if spec.get('hidden'):
        n['hidden'] = 1
    if spec.get('shadow_width'):
        n['shadow'] = spec['shadow_width']
    if n.get('font') in FONT_MERGE:
        n['font'] = FONT_MERGE[n['font']]
    if 'text_color' in spec:
        n['color'] = color(spec['text_color'])
    if 'text_opa' in spec:
        n['topa'] = opa(spec['text_opa'])
    if 'bg_color' in spec:
        n['bg'] = color(spec['bg_color'])
    if 'bg_opa' in spec:
        n['bgo'] = opa(spec['bg_opa'])
    if 'border_color' in spec:
        n['border'] = color(spec['border_color'])
    if 'border_width' in spec:
        n['bw'] = spec['border_width']
    if 'radius' in spec:
        n['radius'] = spec['radius']
    if 'opa' in spec:
        n['opa'] = opa(spec['opa'])
    acts = parse_actions(spec)
    if acts:
        n['act'] = acts
    kids = []
    for ch in (spec.get('widgets') or []):
        cn = parse_node(ch)
        if cn:
            kids.append(cn)
    if kids:
        n['k'] = kids
    return n


FONT_MERGE = {'mdi_icons_20': 'mdi_icons', 'mdi_icons_wx32': 'mdi_icons_36', 'mdi_icons_120': 'mdi_icons_72', 'ui_font_notify_title': 'ui_font_song_sm', 'ui_font_notify_sm': 'ui_font_medium', 'ui_font_notify_large': 'ui_font_large', 'ui_font_temp_big': 'ui_font_temp_mid', 'ui_font_clock': 'ui_font_temp_mid', 'ui_font_wx': 'ui_font_large', 'ui_font_ha': 'ui_font_xlarge'}

# 2.0 字号就近对齐表：减少字号档位，模拟页与固件 fonts.yaml 严格一致
#   文本 5 档：12 / 16 / 20 / 32 / 48；图标 5 档：12 / 20 / 36 / 44 / 72
FONT_SIZE_ALIGN = {
    'ui_font_large': 20,          # 26 -> 20
    'ui_font_temp_mid': 48,       # 64 -> 48
    'ui_font_home_time': 64,      # 首页大时钟 64
    'mdi_icons': 20,              # 16 -> 20
    'mdi_icons_28': 36,           # 28 -> 36（就近对齐）
    'mdi_icons_36': 36            # 32 -> 36
}


def parse_fonts():
    hmp_fonts = os.path.join(os.path.dirname(ROOT), 'ha_mobile_panel', 'ui_ha_mobile_panel', 'fonts.yaml')
    fp = hmp_fonts if os.path.isfile(hmp_fonts) else os.path.join(UI, 'fonts.yaml')
    d = yaml.load(io.open(fp, encoding='utf-8'), Loader=Loader)
    out = {}
    for f in d:
        fid = f.get('id')
        if not fid:
            continue
        sz = FONT_SIZE_ALIGN.get(fid, f.get('size', 16))
        out[fid] = {'s': sz,
                    'mdi': 1 if 'materialdesignicons' in str(f.get('file', '')) else 0}
    return out


def parse_light_rooms():
    """从 page_light.yaml 提取三级灯格表（N/CAT/I1/I2/OFF/CNT/RN）"""
    s = io.open(os.path.join(UI, 'page_light.yaml'), encoding='utf-8').read()

    def body(name):
        m = re.search(r'%s\[\]\s*=\s*\{(.*?)\};' % re.escape(name), s, re.S)
        assert m, name
        return re.sub(r'//[^\n]*', '', m.group(1))

    def strs(name):
        return re.findall(r'"([^"]*)"', body(name))

    def ints(name):
        return [int(x) for x in re.findall(r'-?\d+', body(name))]

    def unesc(t):
        # 源码里是 C++ 通用字符名（"\U000F0769" 字面量），转成真实 Unicode 字符
        return re.sub(r'\\U([0-9A-Fa-f]{8})', lambda m: chr(int(m.group(1), 16)), t)

    N = [unesc(x) for x in strs('N')]
    CAT = [unesc(x) for x in strs('CAT')]
    I1 = ints('I1')
    I2 = ints('I2')
    OFF = ints('OFF')
    CNT = ints('CNT')
    RN = strs('RN')
    assert len(N) == len(CAT) == len(I1) == len(I2) == 24
    assert len(OFF) == len(CNT) == len(RN) == 6
    return {'N': N, 'CAT': CAT, 'I1': I1, 'I2': I2, 'OFF': OFF, 'CNT': CNT, 'RN': RN}


def _b64(data):
    return base64.b64encode(data).decode('ascii')


def build_font_faces(charset_text):
    mdi = os.path.join(FONTS_DIR, 'materialdesignicons-webfont.ttf')
    noto = os.path.join(FONTS_DIR, 'NotoSansSC-SemiBold.ttf')
    faces = []
    if os.path.exists(mdi):
        faces.append("@font-face{font-family:'MDI';src:url(data:font/ttf;base64,%s) format('truetype');"
                     "font-weight:normal;font-style:normal}" % _b64(open(mdi, 'rb').read()))
    if os.path.exists(noto):
        try:
            from fontTools import subset
            opts = subset.Options()
            opts.layout_features = []
            opts.notdef_outline = True
            opts.recalc_bounds = True
            opts.drop_tables += ['DSIG']
            font = subset.load_font(noto, opts)
            st = subset.Subsetter(opts)
            st.populate(text=charset_text)
            st.subset(font)
            tmp = tempfile.NamedTemporaryFile(suffix='.ttf', delete=False).name
            subset.save_font(font, tmp, opts)
            data = open(tmp, 'rb').read()
            os.unlink(tmp)
            faces.append("@font-face{font-family:'NotoSC';src:url(data:font/ttf;base64,%s) format('truetype');"
                         "font-weight:600;font-style:normal}" % _b64(data))
            print('noto subset: %d chars -> %.0f KB' % (len(set(charset_text)), len(data) / 1024.0))
        except Exception as e:
            print('noto subset failed (%s), fallback to relative url' % e)
            faces.append("@font-face{font-family:'NotoSC';src:url('../fonts/NotoSansSC-SemiBold.ttf') format('truetype');"
                         "font-weight:600;font-style:normal}")
    return '\n  '.join(faces)


def _pick(explicit, local, hmp, label):
    if explicit:
        p = os.path.abspath(explicit)
        if not os.path.isdir(p):
            raise SystemExit('%s not found: %s' % (label, p))
        return p
    if os.path.isdir(local):
        return local
    if os.path.isdir(hmp):
        return hmp
    raise SystemExit('%s not found (tried %s and %s)' % (label, local, hmp))


def main():
    global UI, FONTS_DIR
    ap = argparse.ArgumentParser(description='HMP 2.0 预览模拟器生成器')
    ap.add_argument('--ui', help='1.0 基线 ui_ha_home_portal 目录（默认自动查找）')
    ap.add_argument('--fonts', help='字体目录（默认自动查找）')
    args = ap.parse_args()
    UI = _pick(args.ui, os.path.join(ROOT, 'ui_ha_home_portal'),
               os.path.join(LEGACY_1X_BASE, 'ui_ha_home_portal'), 'UI dir')
    FONTS_DIR = _pick(args.fonts, os.path.join(ROOT, 'fonts'),
                      os.path.join(LEGACY_1X_BASE, 'fonts'), 'fonts dir')
    print('baseline UI:', UI)
    print('baseline fonts:', FONTS_DIR)

    model = {'pages': [], 'titles': PAGE_TITLES}
    order = []
    for f in PAGE_FILES:
        d = yaml.load(io.open(os.path.join(UI, f), encoding='utf-8'), Loader=Loader)
        for p in ((d or {}).get('lvgl', {}).get('pages') or []):
            pid = str(p['id'])
            node = {'id': pid,
                    'bgo': opa(p.get('bg_opa')) if 'bg_opa' in p else 0.0,
                    'bg': color(p.get('bg_color', 0x0A0F18))}
            kids = []
            for w in (p.get('widgets') or []):
                cn = parse_node(w)
                if cn:
                    kids.append(cn)
            node['k'] = kids
            model['pages'].append(node)
            if pid not in order:
                order.append(pid)
    missing = [p for p in order if p not in PAGE_TITLES]
    if missing:
        raise SystemExit('missing titles: %s' % missing)

    fonts = parse_fonts()
    rooms = parse_light_rooms()
    # HMP 2.0 灯名与固件一致：电视柜灯 -> 电视灯（1.0 基线仍保留旧名）
    rooms['N'] = [x.replace('电视柜灯', '电视灯') for x in rooms['N']]

    tpl = io.open(TEMPLATE, encoding='utf-8').read()
    j_fonts = json.dumps(fonts, ensure_ascii=False, separators=(',', ':'))
    j_model = json.dumps(model, ensure_ascii=False, separators=(',', ':'))
    j_rooms = json.dumps(rooms, ensure_ascii=False, separators=(',', ':'))
    def _img_path(name):
        for d in (CURTAIN_ASSETS, SETTINGS_ASSETS, os.path.join(ROOT, 'assets')):
            p = os.path.join(d, name + '.png')
            if os.path.exists(p): return p
        raise FileNotFoundError(name)
    j_images = json.dumps({name: 'data:image/png;base64,' + _b64(open(_img_path(name), 'rb').read())
                           for name in IMAGE_NAMES}, ensure_ascii=False, separators=(',', ':'))

    charset_text = tpl + j_model + j_rooms + '\u3000'   # 两字键名中间占位用的全角空格
    faces = build_font_faces(charset_text)
    html = (tpl.replace('/*__FONT_FACES__*/', faces)
               .replace('/*__FONTS__*/', j_fonts)
               .replace('/*__MODEL__*/', j_model)
               .replace('/*__LIGHTROOMS__*/', j_rooms)
               .replace('/*__IMAGES__*/', j_images))
    os.makedirs(PREVIEW, exist_ok=True)
    io.open(OUT, 'w', encoding='utf-8', newline='\n').write(html)

    def cnt(n):
        return 1 + sum(cnt(k) for k in (n.get('k') or []))

    nodes = sum(cnt(k) for p in model['pages'] for k in p.get('k', []))
    print('OK preview/index.html  pages=%d widgets=%d  size=%.1f KB' %
          (len(model['pages']), nodes, len(html) / 1024.0))
    print('pages:', ', '.join(order))


if __name__ == '__main__':
    main()
