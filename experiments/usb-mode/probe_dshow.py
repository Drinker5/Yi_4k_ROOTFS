"""One local DirectShow capture. No video files, network or audio."""
import argparse
import re
import subprocess as sp
import sys

CAMERA = 'Amba Video Class MJPG+H264'
OUTPUT = ['-map','0:v:0','-c:v','copy','-frames:v','30','-flush_packets','1',
          '-f','framehash','pipe:1','-map','0:v:0','-c:v','rawvideo',
          '-threads:v','1','-frames:v','30','-flush_packets','1','-f','framehash','pipe:2']


def run(cmd, timeout=12, data=None):
    try:
        p = sp.run(cmd, input=data, capture_output=True, timeout=timeout)
        out, err, rc = p.stdout, p.stderr, p.returncode
    except sp.TimeoutExpired as e:
        out, err, rc = e.stdout or b'', e.stderr or b'', 'timeout'
    def hashes(buf):
        return re.findall(rb'(?m)^0,\s*[-0-9]+,\s*[-0-9]+,\s*[-0-9]+,\s*[1-9]\d*,\s*([0-9a-f]{64})\s*$', buf)
    packets, frames = hashes(out), hashes(err)
    print(f'exit={rc} packets={len(packets)} decoded={len(frames)} unique={len(set(frames))}')
    if not frames or rc != 0:
        messages = [x for x in err.splitlines() if not x.startswith((b'#',b'0,'))]
        for line in messages[-4:]:
            print(line[:200].decode(errors='replace'))
    return rc, len(packets), len(frames), len(set(frames))


def check(ff, codec, size):
    base = [ff,'-hide_banner','-loglevel','error']
    encoder = ['libx264','-preset','ultrafast','-tune','zerolatency'] if codec == 'h264' else ['mjpeg']
    for src, unique in [('testsrc2',30), ('color=black',1)]:
        source = src + (':' if '=' in src else '=') + f's={size}:r=30'
        data = sp.check_output(base+['-f','lavfi','-i',source,'-frames:v','30','-c:v']+
                               encoder+['-threads','1','-f',codec,'pipe:1'], timeout=10)
        cmd = base+['-f',codec,'-framerate','30','-i','pipe:0']+OUTPUT
        result = run(cmd, data=data)
        if result != (0,30,30,unique):
            raise RuntimeError(result)
    for data in (b'', b'not a jpeg'):
        result = run(cmd, data=data)
        if result[2] or result[0] == 0:
            raise RuntimeError(result)
    if run([sys.executable,'-c','import time;time.sleep(5)'],timeout=0.4) != ('timeout',0,0,0):
        raise RuntimeError('timeout check')
    print('PASS offline')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('ffmpeg')
    parser.add_argument('--live',action='store_true')
    parser.add_argument('--h264',action='store_true')
    args = parser.parse_args()
    codec, size = ('h264','1280x720') if args.h264 else ('mjpeg','848x480')
    if args.live:
        live = ['-f','dshow','-video_size',size,'-framerate','30','-vcodec',codec,'-i','video='+CAMERA]
        result = run([args.ffmpeg,'-hide_banner','-loglevel','error','-nostdin']+live+OUTPUT)
        sys.exit(0 if result[0]==0 and result[2]>=3 and result[3]>1 else 1)
    check(args.ffmpeg, codec, size)

