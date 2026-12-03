"""Wwise 音频包解析：.pck (AKPK) 与 .bnk (BKHD/DIDX/DATA)。

只读文件头和索引表，不解码音频。每条结果给出 wem 在 .pck 文件里的绝对偏移和长度，
预览或导出时再按需截取字节交给 vgmstream 解码。
"""
from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import BinaryIO, Iterator


@dataclass
class WemEntry:
    wem_id: int
    offset: int  # 在 .pck 文件中的绝对偏移
    size: int
    lang: str
    bank_id: int | None = None  # 若来自 .bnk 内嵌，记录所属 bank id
    source: str = "sound"  # sound | external | bank


@dataclass
class PckBank:
    bank_id: int
    offset: int
    size: int
    lang: str


class AkpkError(ValueError):
    pass


def _read_lang_map(data: bytes) -> dict[int, str]:
    if len(data) < 4:
        return {}
    (count,) = struct.unpack_from("<I", data, 0)
    langs: dict[int, str] = {}
    for i in range(count):
        str_off, lang_id = struct.unpack_from("<II", data, 4 + i * 8)
        if str_off >= len(data):
            continue
        utf16 = str_off + 1 < len(data) and data[str_off + 1] == 0
        if utf16:
            end = str_off
            while end + 1 < len(data) and data[end:end + 2] != b"\x00\x00":
                end += 2
            name = data[str_off:end].decode("utf-16-le", "replace")
        else:
            end = data.find(b"\x00", str_off)
            name = data[str_off:end if end >= 0 else None].decode("utf-8", "replace")
        langs[lang_id] = name
    return langs


def _read_table(data: bytes, force_u64: bool = False) -> Iterator[tuple[int, int, int, int]]:
    """产出 (id, offset, size, lang_id)。"""
    if len(data) < 4:
        return
    (count,) = struct.unpack_from("<I", data, 0)
    if count == 0:
        return
    entry_size = (len(data) - 4) // count
    if entry_size not in (20, 24):
        entry_size = 24 if force_u64 else 20
    u64 = entry_size == 24
    for i in range(count):
        base = 4 + i * entry_size
        if u64:
            wid, block, size, start, lang = struct.unpack_from("<QIIII", data, base)
        else:
            wid, block, size, start, lang = struct.unpack_from("<IIIII", data, base)
        offset = start * block if block else start
        yield wid, offset, size, lang


def read_pck(f: BinaryIO) -> tuple[list[PckBank], list[WemEntry]]:
    """解析 .pck，返回 (内嵌 bank 列表, 独立 wem 列表)。"""
    f.seek(0)
    head = f.read(8)
    if len(head) < 8 or head[:4] != b"AKPK":
        raise AkpkError("不是 AKPK 文件")
    (header_size,) = struct.unpack_from("<I", head, 4)
    body = f.read(header_size)
    if len(body) < header_size:
        raise AkpkError("文件头不完整")
    version, langs_size, banks_size, sounds_size = struct.unpack_from("<IIII", body, 0)
    pos = 16
    externals_size = 0
    if 20 + langs_size + banks_size + sounds_size <= header_size:
        (externals_size,) = struct.unpack_from("<I", body, 16)
        if 20 + langs_size + banks_size + sounds_size + externals_size == header_size:
            pos = 20
        else:
            externals_size = 0
    langs = _read_lang_map(body[pos:pos + langs_size])
    pos += langs_size
    banks_raw = body[pos:pos + banks_size]
    pos += banks_size
    sounds_raw = body[pos:pos + sounds_size]
    pos += sounds_size
    ext_raw = body[pos:pos + externals_size]

    def lang_name(lid: int) -> str:
        name = langs.get(lid, str(lid))
        return "sfx" if name.lower() in ("sfx", "") else name

    banks = [PckBank(i, o, s, lang_name(l)) for i, o, s, l in _read_table(banks_raw)]
    wems = [WemEntry(i, o, s, lang_name(l), source="sound") for i, o, s, l in _read_table(sounds_raw)]
    wems += [WemEntry(i, o, s, lang_name(l), source="external") for i, o, s, l in _read_table(ext_raw, force_u64=True)]
    return banks, wems


def read_bnk_wems(f: BinaryIO, base: int, size: int, lang: str, bank_id: int) -> list[WemEntry]:
    """解析位于 base 处、长度 size 的 .bnk，列出其中内嵌的 wem。"""
    end = base + size
    pos = base
    didx: list[tuple[int, int, int]] = []
    data_start = None
    while pos + 8 <= end:
        f.seek(pos)
        hdr = f.read(8)
        if len(hdr) < 8:
            break
        tag, csize = hdr[:4], struct.unpack_from("<I", hdr, 4)[0]
        if tag == b"DIDX":
            raw = f.read(csize)
            didx = [struct.unpack_from("<III", raw, i) for i in range(0, len(raw) - 11, 12)]
        elif tag == b"DATA":
            data_start = pos + 8
        elif tag not in (b"BKHD", b"HIRC", b"STID", b"STMG", b"ENVS", b"PLAT", b"INIT"):
            # 未知块，按长度跳过；长度异常时停止
            if csize > end - pos:
                break
        pos += 8 + csize
    if data_start is None:
        return []
    return [WemEntry(wid, data_start + off, sz, lang, bank_id=bank_id, source="bank") for wid, off, sz in didx]


def scan_pck(path: str) -> list[WemEntry]:
    """列出 .pck 中所有可播放的 wem（独立的 + bank 内嵌的）。"""
    with open(path, "rb") as f:
        banks, wems = read_pck(f)
        for b in banks:
            try:
                wems.extend(read_bnk_wems(f, b.offset, b.size, b.lang, b.bank_id))
            except struct.error:
                continue
    return wems
