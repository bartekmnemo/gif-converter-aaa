#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Local video conversion and preview using FFmpeg."""
import json
import math
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from fractions import Fraction

ROOT = Path(sys.executable if getattr(sys, 'frozen', False) else __file__).resolve().parent
BUNDLED_TOOLS = Path(__file__).resolve().parent / 'ffmpeg-tools'
FLAGS = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def executable(name):
    suffix = '.exe' if os.name == 'nt' else ''
    filename = name + suffix
    winget_roots = []
    if os.name == 'nt':
        for variable, folder in (('LOCALAPPDATA', 'Microsoft/WinGet'), ('ProgramFiles', 'WinGet')):
            base = os.environ.get(variable)
            if base:
                winget_roots.append(Path(base) / folder)
    directories = [BUNDLED_TOOLS, ROOT, ROOT / 'bin', ROOT / 'ffmpeg' / 'bin']
    directories.extend(root / 'Links' for root in winget_roots)
    for folder in directories:
        candidate = folder / filename
        if candidate.is_file():
            return str(candidate)
    found = shutil.which(name)
    if found:
        return found
    for root in winget_roots:
        for candidate in (root / 'Packages').glob(f'Gyan.FFmpeg*/*/bin/{filename}'):
            if candidate.is_file():
                return str(candidate)
    return None


def probe(path, ffprobe):
    p = subprocess.run([ffprobe, '-v', 'error', '-select_streams', 'v:0', '-show_streams', '-show_format', '-of', 'json', str(path)], capture_output=True, text=True, encoding='utf-8', errors='replace', creationflags=FLAGS, timeout=30)
    if p.returncode: raise ValueError(p.stderr.strip() or 'Nie można odczytać filmu.')
    j = json.loads(p.stdout)
    if not j.get('streams'): raise ValueError('Brak ścieżki wideo.')
    s = j['streams'][0]
    w, h = int(s['width']), int(s['height'])
    try:
        sar = Fraction(s.get('sample_aspect_ratio', '1:1').replace(':','/'))
        if sar > 0: w = max(1, round(w * sar))
    except (ValueError, ZeroDivisionError, AttributeError): pass
    rot = s.get('tags', {}).get('rotate', 0)
    for item in s.get('side_data_list', []):
        if 'rotation' in item: rot = item['rotation']
    if round(float(rot)) % 180: w, h = h, w
    def number(x):
        try:
            v = float(x)
            return v if math.isfinite(v) and v > 0 else None
        except (ValueError, TypeError): return None
    duration = number(s.get('duration')) or number(j.get('format', {}).get('duration'))
    try: fps = float(Fraction(s.get('avg_frame_rate', '0/1')))
    except (ValueError, ZeroDivisionError): fps = 0
    return {'w': w, 'h': h, 'duration': duration, 'fps': fps}


def seconds(value):
    value = value.strip().replace(',', '.')
    if not value: return None
    parts = value.split(':')
    if len(parts) > 3: raise ValueError('Czas: sekundy lub HH:MM:SS.sss.')
    out = 0.0
    for index, part in enumerate(parts):
        try:
            v = float(part)
        except ValueError:
            raise ValueError('Podaj czas w sekundach lub w formacie GG:MM:SS.') from None
        if (not math.isfinite(v) or v < 0 or
                (index < len(parts) - 1 and not v.is_integer()) or
                (index > 0 and v >= 60)):
            raise ValueError('Podaj czas w sekundach lub w formacie GG:MM:SS.')
        out = out * 60 + v
    if not math.isfinite(out):
        raise ValueError('Nieprawidłowy czas.')
    return out


def dims(info, w, h, fit, only_shrink=False):
    sw, sh = info['w'], info['h']
    if only_shrink and (not w or sw <= w) and (not h or sh <= h):
        return sw, sh
    if not w and not h: return sw, sh
    if not w: return max(1, round(h * sw / sh)), h
    if not h: return w, max(1, round(w * sh / sw))
    if fit == 'Proporcjonalnie (max)':
        k = min(w/sw, h/sh)
        return max(1, round(sw*k)), max(1, round(sh*k))
    return w, h


def filters(w, h, fps, fit, colors, dither, palette, pixel, phase='single'):
    scale = 'neighbor' if pixel else 'lanczos'
    if fit == 'Wypełnij (przytnij)':
        resize = f'scale={w}:{h}:force_original_aspect_ratio=increase:flags={scale},crop={w}:{h}'
    elif fit == 'Dopasuj (czarne pasy)':
        resize = f'scale={w}:{h}:force_original_aspect_ratio=decrease:flags={scale},pad={w}:{h}:(ow-iw)/2:(oh-ih)/2'
    else: resize = f'scale={w}:{h}:flags={scale}'
    # Normalize non-square source pixels before the selected scaling operation.
    base = f'fps={fps:.8g},scale=round(iw*sar):ih:flags={scale},setsar=1,{resize},setsar=1,format=rgb24'
    # A single palette for the clip is stable; per-frame palette helps changing scenes.
    stat = 'single' if palette == 'Każda klatka' else ('diff' if palette == 'Ruchome obszary' else 'full')
    use = f'dither={dither}' + (':bayer_scale=3' if dither == 'bayer' else '')
    if stat == 'single': use += ':new=1'
    if stat != 'single': use += ':diff_mode=rectangle'
    gen = f'palettegen=max_colors={colors}:reserve_transparent=1:stats_mode={stat}'
    if phase == 'palette': return f'[0:v:0]{base},{gen}[gif]'
    if phase == 'apply': return f'[0:v:0]{base}[b];[b][1:v:0]paletteuse={use}[gif]'
    return f'[0:v:0]{base},split[a][b];[a]{gen}[p];[b][p]paletteuse={use}[gif]'


def make_command(ffmpeg, src, dest, start, duration, w, h, fps, cfg, phase='single', palette_path=None):
    cmd = [ffmpeg, '-hide_banner', '-loglevel', 'error', '-nostdin', '-y', '-filter_complex_threads', '2']
    if start: cmd += ['-ss', f'{start:.6f}']
    if duration is not None: cmd += ['-t', f'{duration:.6f}']
    cmd += ['-i', str(src)]
    if phase == 'apply': cmd += ['-i', str(palette_path)]
    cmd += ['-filter_complex', filters(w,h,fps,cfg['fit'],cfg['colors'],cfg['dither'],cfg['palette'],cfg['pixel'],phase), '-map', '[gif]', '-an']
    if phase == 'palette': cmd += ['-frames:v','1','-c:v','png','-threads','1','-update','1']
    else: cmd += ['-loop', str(cfg['loop']), '-gifflags', '+offsetting+transdiff']
    cmd += ['-progress', 'pipe:1', '-nostats', str(dest)]
    return cmd


def attempts(w, h, fps, target):
    original = w, h, fps
    yield original
    seen = {original}
    if target:
        # Gradually reduce spatial resolution, then frame rate, preserving the aspect ratio.
        for factor, rate in [(0.85,1),(0.70,1),(0.70,.8),(.55,.8),(.45,.65),(.35,.5),(.25,.4),(.16,.3)]:
            candidate = max(1, round(w*factor)), max(1, round(h*factor)), min(fps, max(1, round(fps*rate)))
            if candidate not in seen:
                seen.add(candidate)
                yield candidate


def publish_output(temp, folder, stem):
    """Publish a complete file without replacing a concurrently created GIF."""
    index = 1
    while True:
        name = f'{stem}.gif' if index == 1 else f'{stem}_{index}.gif'
        output = folder / name
        try:
            if os.name == 'nt':
                temp.rename(output)
            else:
                os.link(temp, output)
            return output
        except FileExistsError:
            index += 1


def clip_bounds(info, start_text, end_text):
    start = seconds(start_text) or 0
    end = seconds(end_text)
    if info['duration'] is not None:
        if start >= info['duration']:
            raise ValueError('Początek musi wypadać przed końcem filmu.')
        end = min(end, info['duration']) if end is not None else info['duration']
    if end is not None and end <= start:
        raise ValueError('Koniec musi wypadać po początku fragmentu.')
    return start, end


def preview_frame(ffmpeg, path, position, width, height):
    command = [
        ffmpeg, '-hide_banner', '-loglevel', 'error', '-nostdin', '-filter_threads', '2',
        '-ss', f'{position:.6f}', '-i', str(path), '-map', '0:v:0', '-frames:v', '1',
        '-vf', f'scale=round(iw*sar):ih,setsar=1,scale={width}:{height}:force_original_aspect_ratio=decrease',
        '-f', 'image2pipe', '-c:v', 'png', '-threads', '1', 'pipe:1',
    ]
    result = subprocess.run(command, capture_output=True, timeout=12, creationflags=FLAGS)
    if result.returncode or not result.stdout:
        raise ValueError('Brak klatki w wybranym miejscu.')
    return result.stdout


class Conversion:
    def __init__(self, ffmpeg, events, cancel):
        self.ffmpeg = ffmpeg
        self.events = events
        self.cancel = cancel

    def emit(self, kind, *values):
        self.events.put((kind, values))

    def encode(self, command, duration=None):
        if self.cancel.is_set():
            raise InterruptedError()
        with tempfile.TemporaryFile() as errors:
            process = subprocess.Popen(
                command, stdout=subprocess.PIPE, stderr=errors, text=True,
                encoding='utf-8', errors='replace', creationflags=FLAGS,
            )
            lines = queue.Queue()

            def read_progress():
                try:
                    for line in process.stdout:
                        lines.put(line)
                finally:
                    lines.put(None)

            reader = threading.Thread(target=read_progress, daemon=True)
            reader.start()
            last_percent = 0
            try:
                while True:
                    if self.cancel.is_set():
                        process.terminate()
                        try:
                            process.wait(timeout=3)
                        except subprocess.TimeoutExpired:
                            process.kill()
                        raise InterruptedError()
                    try:
                        line = lines.get(timeout=.1)
                    except queue.Empty:
                        continue
                    if line is None:
                        break
                    if duration and line.startswith('out_time_us='):
                        try:
                            percent = min(99, int(int(line.split('=', 1)[1]) / 10_000 / duration))
                        except ValueError:
                            continue
                        if percent > last_percent:
                            last_percent = percent
                            self.emit('file_progress', percent)
                if process.wait():
                    errors.seek(0)
                    detail = errors.read().decode('utf-8', 'replace').strip()
                    raise RuntimeError(detail or f'FFmpeg zakończył pracę z kodem {process.returncode}.')
            finally:
                if process.poll() is None:
                    process.kill()
                process.wait()
                reader.join()
                process.stdout.close()

    def convert_file(self, src, info, bounds, config):
        start, end = bounds
        duration = end - start if end is not None else None
        width, height = dims(info, config['width'], config['height'], config['fit'], config.get('only_shrink', False))
        folder = Path(config['folder']) if config['folder'] else src.parent
        fd, name = tempfile.mkstemp(suffix='.gif', prefix='.gifconvert_', dir=folder)
        os.close(fd)
        temp = Path(name)
        try:
            for attempt, (w, h, fps) in enumerate(attempts(width, height, config['fps'], config['limit']), 1):
                settings = f'{w} × {h} px · {fps:g} kl./s'
                if config['palette'] == 'Każda klatka':
                    self.emit('phase', 'Konwersja GIF-a', attempt, settings, duration is not None)
                    self.encode(make_command(self.ffmpeg, src, temp, start, duration, w, h, fps, config), duration)
                else:
                    with tempfile.TemporaryDirectory() as work:
                        palette = Path(work) / 'palette.png'
                        self.emit('phase', 'Analiza kolorów', attempt, settings, False)
                        self.encode(make_command(self.ffmpeg, src, palette, start, duration, w, h, fps, config, 'palette'))
                        self.emit('phase', 'Zapis GIF-a', attempt, settings, duration is not None)
                        self.encode(make_command(self.ffmpeg, src, temp, start, duration, w, h, fps, config, 'apply', palette), duration)
                size = temp.stat().st_size
                if size <= 0:
                    raise RuntimeError('FFmpeg utworzył pusty plik.')
                if not config['limit'] or size <= config['limit']:
                    if self.cancel.is_set():
                        raise InterruptedError()
                    return publish_output(temp, folder, src.stem), settings, size
                self.emit('oversize', attempt, size)
            raise ValueError('Nie udało się zmieścić w limicie rozmiaru.')
        finally:
            try:
                temp.unlink(missing_ok=True)
            except OSError as error:
                self.emit('log', f'Plik tymczasowy {temp.name}: {error}')

    def run(self, jobs, config):
        succeeded = failed = 0
        cancelled = False
        try:
            for index, (src, info, bounds) in enumerate(jobs, 1):
                if self.cancel.is_set():
                    cancelled = True
                    break
                self.emit('current', src, index, len(jobs))
                try:
                    result = self.convert_file(src, info, bounds, config)
                    self.emit('result', src, *result)
                    succeeded += 1
                except InterruptedError:
                    self.emit('cancelled_file', src)
                    cancelled = True
                    break
                except Exception as error:
                    self.emit('file_error', src, str(error))
                    failed += 1
                self.emit('queue_progress', index, len(jobs))
        finally:
            self.emit('done', succeeded, failed, cancelled)
