"""Generate desktop, web and Android icons from shared geometry (FFmpeg + librsvg)."""
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
BRIDGE = 'M34 67H48C63 67 65 47 80 47H94V61H80C65 61 63 81 48 81H34Z'
RAIL = ('M34 28h7a5 5 0 0 1 4.8 6.4C38.5 50 38.5 78 45.8 93.6'
        'A5 5 0 0 1 41 100h-7a5 5 0 0 1-4.8-3.6C20.6 78 20.6 50 29.2 31.6A5 5 0 0 1 34 28Z')
BACKGROUND = 'M31 4H97a27 27 0 0 1 27 27v66a27 27 0 0 1-27 27H31A27 27 0 0 1 4 97V31A27 27 0 0 1 31 4Z'
DARK, BLUE, LIGHT = '#151D2B', '#609FFF', '#F1F5FB'


def svg(symbolic=False):
    background = '' if symbolic else f'  <rect x="4" y="4" width="120" height="120" rx="27" fill="{DARK}"/>\n'
    bridge, rail = ('#DCE8FF',) * 2 if symbolic else (BLUE, LIGHT)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128">\n{background}'
            f'  <path d="{BRIDGE}" fill="{bridge}"/>\n'
            f'  <g fill="{rail}">\n    <path d="{RAIL}"/>\n'
            f'    <path transform="translate(128 0) scale(-1 1)" d="{RAIL}"/>\n  </g>\n</svg>\n')


def android(symbolic=False):
    def path(color, geometry):
        return f'<path android:fillColor="{color}" android:pathData="{geometry}" />'

    bridge, rail = ('#FFFFFF',) * 2 if symbolic else (BLUE, LIGHT)
    size = 24 if symbolic else 48
    background = '' if symbolic else f'    {path(DARK, BACKGROUND)}\n'
    return (f'<vector xmlns:android="http://schemas.android.com/apk/res/android"\n'
            f'    android:width="{size}dp" android:height="{size}dp"\n'
            f'    android:viewportWidth="128" android:viewportHeight="128">\n{background}'
            f'    {path(bridge, BRIDGE)}\n    {path(rail, RAIL)}\n'
            f'    <group android:pivotX="64" android:scaleX="-1">\n'
            f'        {path(rail, RAIL)}\n    </group>\n</vector>\n')


def png(source, output, size):
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-threads', '1', '-width', str(size),
                    '-height', str(size), '-i', str(source), '-frames:v', '1',
                    '-threads', '1', '-update', '1', str(output)], check=True)


if __name__ == '__main__':
    assets = ROOT / 'assets'
    public = ROOT / 'desktop/public'
    drawable = ROOT / 'android/app/src/main/res/drawable'
    (assets / 'assistant.svg').write_text(svg())
    (assets / 'assistant-symbolic.svg').write_text(svg(True))
    png(assets / 'assistant.svg', assets / 'assistant.png', 512)
    png(assets / 'assistant-symbolic.svg', assets / 'assistant-tray.png', 64)
    for name in ('assistant.svg', 'assistant.png'):
        (public / name).write_bytes((assets / name).read_bytes())
    (drawable / 'ic_harness.xml').write_text(android())
    (drawable / 'ic_harness_notification.xml').write_text(android(True))
