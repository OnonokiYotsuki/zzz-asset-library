"""CRI USM 视频容器：只读取基本信息（分辨率、帧数、帧率），不解密、不转码。

块结构（大端）：4B 类型（CRID/@SFV/@SFA/@CUE）+ 4B 长度 + 扩展头（+1 字节为长度）+ 载荷 + 尾部填充。
视频流（VP9）首个数据块的载荷以 32 字节 IVF 头（DKIF）开头，里面就有分辨率和帧数。
"""
from __future__ import annotations

import struct
from dataclasses import dataclass


@dataclass
class UsmInfo:
    codec: str = ""
    width: int | None = None
    height: int | None = None
    frames: int | None = None
    fps: float | None = None
    has_audio: bool = False

    @property
    def duration(self) -> float | None:
        if self.frames and self.fps:
            return round(self.frames / self.fps, 2)
        return None


def read_usm_info(path: str, max_bytes: int = 4 << 20) -> UsmInfo:
    info = UsmInfo()
    with open(path, "rb") as f:
        data = f.read(max_bytes)
    pos = 0
    first_video = True
    while pos + 0x20 <= len(data):
        magic = bytes(b & 0x7F for b in data[pos:pos + 4])
        (csize,) = struct.unpack_from(">I", data, pos + 4)
        end = pos + 8 + csize
        if csize < 0x10 or magic not in (b"CRID", b"@SFV", b"@SFA", b"@CUE"):
            break
        ext = data[pos + 9]
        (pad,) = struct.unpack_from(">H", data, pos + 10)
        dtype = data[pos + 15] & 3
        start, stop = pos + 8 + ext, min(pos + 8 + csize - pad, len(data))
        if magic == b"@SFA":
            info.has_audio = True
        elif magic == b"@SFV" and dtype == 0 and data[start:start + 4] != b"@UTF" and first_video:
            first_video = False
            head = data[start:stop]
            if head[:4] == b"DKIF" and len(head) >= 32:
                info.codec = head[8:12].decode("ascii", "replace")
                info.width, info.height = struct.unpack_from("<HH", head, 12)
                rate, scale, frames = struct.unpack_from("<III", head, 16)
                info.frames = frames
                if rate and scale:
                    info.fps = rate / scale
            elif head[:4] in (b"\x00\x00\x00\x01",) or head[:3] == b"\x00\x00\x01":
                info.codec = "H264"
        if end > len(data):
            break
        pos = end
    return info
