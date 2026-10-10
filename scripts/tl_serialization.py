# BinaryReader and TLObject methods copied unchanged from Telethon (MIT), commit dab6bc4d4fc0c7815f6f19c6f643d9f75d2d930c:
# https://github.com/LonamiWebs/Telethon/blob/dab6bc4d4fc0c7815f6f19c6f643d9f75d2d930c/telethon/extensions/binaryreader.py
# https://github.com/LonamiWebs/Telethon/blob/dab6bc4d4fc0c7815f6f19c6f643d9f75d2d930c/telethon/tl/tlobject.py
"""
MIT License

Copyright (c) 2016-Present LonamiWebs

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""

import struct
from io import BytesIO


class BinaryReader:
    """
    Small utility class to read binary data.
    """

    def __init__(self, data):
        self.stream = data or b""
        self.position = 0
        self._last = None  # Should come in handy to spot -404 errors

    def read_byte(self):
        """Reads a single byte value."""
        (value,) = struct.unpack_from("<B", self.stream, self.position)
        self.position += 1
        return value

    def read_int(self, signed=True):
        """Reads an integer (4 bytes) value."""
        fmt = "<i" if signed else "<I"
        (value,) = struct.unpack_from(fmt, self.stream, self.position)
        self.position += 4
        return value

    def read(self, length=-1):
        """Read the given amount of bytes, or -1 to read all remaining."""
        if length >= 0:
            result = self.stream[self.position : self.position + length]
            self.position += length
        else:
            result = self.stream[self.position :]
            self.position += len(result)
        if (length >= 0) and (len(result) != length):
            raise BufferError(
                "No more data left to read (need {}, got {}: {}); last read {}".format(
                    length, len(result), repr(result), repr(self._last)
                )
            )

        self._last = result
        return result

    def tgread_bytes(self):
        """
        Reads a Telegram-encoded byte array, without the need of
        specifying its length.
        """
        first_byte = self.read_byte()
        if first_byte == 254:
            length = (
                self.read_byte() | (self.read_byte() << 8) | (self.read_byte() << 16)
            )
            padding = length % 4
        else:
            length = first_byte
            padding = (length + 1) % 4

        data = self.read(length)
        if padding > 0:
            padding = 4 - padding
            self.read(padding)

        return data


class TLObject:
    @staticmethod
    def serialize_bytes(data):
        """Write bytes by using Telegram guidelines"""
        if not isinstance(data, bytes):
            if isinstance(data, str):
                data = data.encode("utf-8")
            else:
                raise TypeError("bytes or str expected, not {}".format(type(data)))

        r = []
        if len(data) < 254:
            padding = (len(data) + 1) % 4
            if padding != 0:
                padding = 4 - padding

            r.append(bytes([len(data)]))
            r.append(data)

        else:
            padding = len(data) % 4
            if padding != 0:
                padding = 4 - padding

            r.append(
                bytes(
                    [
                        254,
                        len(data) % 256,
                        (len(data) >> 8) % 256,
                        (len(data) >> 16) % 256,
                    ]
                )
            )
            r.append(data)

        r.append(bytes(padding))
        return b"".join(r)


class BinaryWriter(BytesIO):
    """Write raw bytes and TL strings to an in-memory buffer."""

    def write_string(self, text: str) -> None:
        data = text.encode("utf-8")
        if len(data) >= 1 << 24:
            raise ValueError("TL string exceeds 24-bit length")
        self.write(TLObject.serialize_bytes(data))
