"""把模拟器 PAGE_V2 的二三级页面布局落地到固件 page_*.yaml。

保留各文件 lvgl: 之前的 script: 段，替换 lvgl: 段；按页面把模拟器 act 映射为
ESPHome 动作（复用固件已有脚本/全局变量）。
"""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import v2_yaml_gen as G

UI = pathlib.Path(__file__).resolve().parents[2] / 'ha_mobile_panel' / 'ui_ha_mobile_panel'
DATA = json.loads(G.DATA.read_text(encoding='utf-8'))


def act_lines(page, a, ind):
    p = ' ' * (ind + 2)
    if 'go' in a:
        if page == 'light_page' and a['go'] == 'light_detail_page':
            return []  # hmp_room_tap 内部已切页
        return [p + '- lvgl.page.show: ' + a['go']]
    ev = a.get('ev')
    if ev == 'set':
        return [p + '- script.execute:',
                p + '    id: hmp_set',
                p + '    entity: "' + a['entity'] + '"',
                p + '    service: "' + a['service'] + '"',
                p + '    data: "{}"']
    if ev == 'room':
        return [p + '- script.execute:',
                p + '    id: hmp_room_tap',
                p + '    room: ' + str(a['room'])]
    if ev == 'cell':
        return [p + '- script.execute:',
                p + '    id: hmp_light_toggle_cell',
                p + '    cell: ' + str(a['cell'])]
    if ev == 'target':
        # globals.set 的 value 是 C++ 表达式：std::string 必须带 C++ 双引号字面量
        return [p + '- globals.set: {id: hmp_target_name, value: \'"' + a['name'] + '"\'}']
    if ev == 'curtain_cmd':
        return [p + '- globals.set: {id: hmp_curtain_cmd, value: \'"' + a['cmd'] + '"\'}',
                p + "- lambda: 'id(hmp_curtain_cmd_ms) = millis();'",
                p + '- script.execute: hmp_curtain_state_refresh']
    if ev == 'temp':
        return [p + '- script.execute:',
                p + '    id: hmp_climate_adjust',
                p + '    delta: ' + str(a['delta'])]
    if ev in ('mode', 'fan', 'beep', 'disp'):
        # 2.0 空调控制按钮：刷新本地命令时间戳（真实状态由 HA 数据帧回灌）
        return [p + "- lambda: 'id(hmp_climate_cmd_ms) = millis();'"]
    if ev == 'play_pause':
        ent = 'media_player.hifi_usb_audio' if page == 'audio_page' else 'media_player.esplayer_main'
        return [p + '- script.execute:',
                p + '    id: hmp_set',
                p + '    entity: "' + ent + '"',
                p + '    service: "media_player/media_play_pause"',
                p + '    data: "{}"']
    if ev in ('previous', 'next'):
        ent = 'media_player.hifi_usb_audio' if page == 'audio_page' else 'media_player.esplayer_main'
        return [p + '- script.execute:',
                p + '    id: hmp_set',
                p + '    entity: "' + ent + '"',
                p + '    service: "media_player/media_' + ('previous' if ev == 'previous' else 'next') + '_track"',
                p + '    data: "{}"']
    if ev == 'audio_power':
        return [p + '- script.execute: hmp_audio_power']
    if ev in ('mute_toggle', 'repeat_all', 'shuffle_toggle'):
        sid = 'hmp_audio_adjust' if page == 'audio_page' else 'hmp_media_adjust'
        return [p + '- script.execute:',
                p + '    id: ' + sid,
                p + '    delta: 0']
    if 'script' in a:
        s = a['script']
        if s == 'hcp_media_detail_refresh':
            return [p + '- lambda: |-',
                    p + '    // 媒体播放区切换由 HA 数据帧回灌']
        return [p + '- script.execute: ' + s]
    return [p + '# TODO act: ' + json.dumps(a, ensure_ascii=False)]


# monkeypatch 转换器 act_yaml，注入页面上下文
_orig_act = G.act_yaml
_cur_page = [None]


def act_yaml_ctx(acts, ind):
    if not acts:
        return []
    lines = [' ' * ind + 'on_press:']
    seen = set()
    for a in acts:
        for l in act_lines(_cur_page[0], a, ind):
            if l not in seen:
                seen.add(l)
                lines.append(l)
    return lines


G.act_yaml = act_yaml_ctx

PAGES = [
    'scene_page',
    'light_page',
    'light_detail_page',
    'curtain_page',
    'curtain_detail_page',
    'climate_detail_page',
    'music_page',
    'audio_page',
]

FILE_FOR = {
    'scene_page': 'page_scene.yaml',
    'light_page': 'page_light.yaml',
    'light_detail_page': 'page_light.yaml',
    'curtain_page': 'page_curtain.yaml',
    'curtain_detail_page': 'page_curtain.yaml',
    'climate_detail_page': 'page_climate.yaml',
    'music_page': 'page_music.yaml',
    'audio_page': 'page_audio.yaml',
}

def page_block(name):
    """生成单页的 '    - id: ...' 块（去掉 lvgl: / pages: 外壳）。"""
    full = G.gen_page(name, DATA[name])
    if name == 'audio_page':
        # ESPHome 全局 ID 唯一：音:响页与音乐页同用 v2mp_ 前缀，改 v2a_ 避免冲突
        full = full.replace('v2mp_', 'v2a_')
    lines = full.splitlines()
    i = next(k for k, l in enumerate(lines) if l.startswith('    - id: '))
    return '\n'.join(lines[i:]).rstrip('\n') + '\n'


def apply_file(fp, names, keep_old=()):
    s = fp.read_text(encoding='utf-8').replace('\r\n', '\n')
    idx = s.find('\nlvgl:')
    head = s[:idx].rstrip('\n') + '\n' if idx >= 0 else ''
    # 保留的旧页块（如 climate_page）
    old_blocks = []
    if keep_old:
        lv = s[idx:] if idx >= 0 else ''
        for kp in keep_old:
            m0 = lv.find('    - id: ' + kp + '\n')
            assert m0 >= 0, (fp, kp)
            m1 = lv.find('\n    - id: ', m0 + 10)
            old_blocks.append(lv[m0:m1 + 1] if m1 >= 0 else lv[m0:].rstrip('\n') + '\n')
    parts = ['lvgl:', '  pages:'] + old_blocks
    for n in names:
        _cur_page[0] = n
        parts.append(page_block(n))
    content = head + '\n' + '\n'.join(parts)
    fp.write_bytes(content.replace('\n', '\r\n').encode('utf-8'))
    print('applied', fp.name, '<-', names, 'keep_old=', keep_old)


if __name__ == '__main__':
    apply_file(UI / 'page_scene.yaml', ['scene_page'])
    apply_file(UI / 'page_light.yaml', ['light_page', 'light_detail_page'])
    apply_file(UI / 'page_curtain.yaml', ['curtain_page', 'curtain_detail_page'])
    apply_file(UI / 'page_climate.yaml', ['climate_detail_page'], keep_old=['climate_page'])
    apply_file(UI / 'page_music.yaml', ['music_page'])
    apply_file(UI / 'page_audio.yaml', ['audio_page'])
