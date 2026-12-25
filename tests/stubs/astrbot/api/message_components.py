"""astrbot.api.message_components stub。"""

import base64


class Plain:
    type = "Plain"

    def __init__(self, text):
        self.text = text


class Image:
    type = "Image"

    def __init__(self, file):
        self.file = file

    @staticmethod
    def fromBytes(byte: bytes):
        return Image("base64://" + base64.b64encode(byte).decode("ascii"))

    @staticmethod
    def fromFileSystem(path):
        return Image(path)


class At:
    def __init__(self, qq=None, name=""):
        self.qq = qq
        self.name = name


class AtAll(At):
    def __init__(self):
        super().__init__(qq="all")
