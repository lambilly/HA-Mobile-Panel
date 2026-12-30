"""把模拟器 PAGE_V2 节点 JSON 转成 ESPHome LVGL 页面 YAML 片段。

用法：
  python hmp_firmware/tools/v2_yaml_gen.py <page_name> [page_name ...]
  输出 lvgl.pages 列表片段（4 空格缩进），供合并到 ha_mobile_panel/ui_ha_mobile_panel/page_*.yaml。
"""
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
DATA = HERE / '_page_v2.json'

ALIGN_MAP = {
    'TOP_LEFT': 'top_left', 'TOP_MID': 'top_mid', 'TOP_RIGHT': 'top_right',
    'LEFT_MID': 'left_mid', 'CENTER': 'center', 'RIGHT_MID': 'right_mid',
    'BOTTOM_LEFT': 'bottom_left', 'BOTTOM_MID': 'bottom_mid', 'BOTTOM_RIGHT': 'bottom_right',
}


def esc_text(s):
    out = []
    for c in str(s):
        o = ord(c)
        if 0xE000 <= o <= 0xF8FF or o >= 0xF0000:
            out.append('\\U%08X' % o)
        elif c == '\\':
            out.append('\\\\')
        elif c == '"':
            out.append('\\"')
        else:
            out.append(c)
    return '"' + ''.join(out) + '"'


def hexcol(c):
    c = c.strip().lstrip('#')
    return '0x' + c.upper()


def opa(v):
    return '%d%%' % max(0, min(100, round(float(v) * 100)))


def scaled(nodes, factor):
    """按 factor 等比缩放坐标/尺寸（HCP 音乐页 2/3 适配）。"""
    out = []
    for n in nodes:
        m = dict(n)
        for k in ('x', 'y', 'w', 'h', 'radius', 'border_width'):
            if k in m and isinstance(m[k], (int, float)):
                m[k] = round(m[k] * factor)
        if 'k' in m:
            m['k'] = scaled(m['k'], factor)
        out.append(m)
    return out


def act_yaml(acts, ind):
    """把模拟器 act 映射为 ESPHome on_press 动作。"""
    if not acts:
        return []
    lines = [' ' * ind + 'on_press:']
    for a in acts:
        if 'go' in a:
            lines.append(' ' * (ind + 2) + '- lvgl.page.show: ' + a['go'])
        elif 'script' in a:
            lines.append(' ' * (ind + 2) + '- script.execute: ' + a['script'])
        else:
            lines.append(' ' * (ind + 2) + '# TODO act: ' + json.dumps(a, ensure_ascii=False))
    return lines


def emit(n, ind, lines):
    t = n.get('t', 'obj')
    kind = {'label': 'label', 'obj': 'obj', 'button': 'button', 'image': 'image'}.get(t, 'obj')
    pad = ' ' * ind
    lines.append(pad + '- ' + kind + ':')
    # 列表项 "- kind:" 中 kind: 起于 ind+2，其属性必须缩进到 ind+4 才归属该 widget
    p = ind + 4
    pp = ' ' * p

    def kv(key, val):
        lines.append(pp + key + ': ' + str(val))

    if 'id' in n:
        kv('id', n['id'])
    if 'align' in n:
        kv('align', ALIGN_MAP.get(n['align'], n['align'].lower()))
    for src, dst in (('x', 'x'), ('y', 'y'), ('w', 'width'), ('h', 'height')):
        if src in n and n[src] is not None:
            kv(dst, int(round(n[src])))
    if t == 'label':
        kv('text', esc_text(n.get('text', '')))
        kv('text_font', n.get('font', 'ui_font_small'))
        if 'color' in n:
            kv('text_color', hexcol(n['color']))
        if 'ta' in n:
            kv('text_align', n['ta'].lower())
        if 'lm' in n:
            kv('long_mode', n['lm'])
        return
    # obj / button / image
    if 'bg' in n:
        kv('bg_color', hexcol(n['bg']))
    if 'bgo' in n and t != 'image':
        kv('bg_opa', opa(n['bgo']))
    if 'border' in n:
        kv('border_color', hexcol(n['border']))
    if 'bw' in n:
        kv('border_width', int(n['bw']))
    if t != 'image':
        kv('outline_width', 0)
    if 'radius' in n:
        kv('radius', int(n['radius']))
    if t != 'image':
        kv('pad_all', 0)
    if t == 'button':
        kv('clickable', 'true')
    if t == 'image':
        kv('src', n['src'])
        kv('clickable', 'false')
    lines.extend(act_yaml(n.get('act'), p))
    if n.get('k'):
        lines.append(pp + 'widgets:')
        for ch in n['k']:
            emit(ch, p + 2, lines)


def gen_page(name, nodes, bg='0x0A0F18', bg_opa='0%'):
    lines = ['lvgl:', '  pages:', '    - id: ' + name,
             '      width: 480', '      height: 320',
             '      bg_color: ' + bg, '      bg_opa: ' + bg_opa,
             '      scrollable: false', '      scrollbar_mode: "OFF"',
             '      on_load:', "        - lambda: 'id(hmp_current_page) = 255;'",
             '      widgets:']
    for n in nodes:
        # HCP 音乐页 2/3 缩放由外层容器承担
        if 'scale' in n and n.get('k'):
            m = dict(n)
            m['k'] = scaled(n['k'], float(n['scale']))
            del m['scale']
            emit(m, 8, lines)
        else:
            emit(n, 8, lines)
    return '\n'.join(lines) + '\n'


if __name__ == '__main__':
    data = json.loads(DATA.read_text(encoding='utf-8'))
    for name in sys.argv[1:]:
        print(gen_page(name, data[name]))
