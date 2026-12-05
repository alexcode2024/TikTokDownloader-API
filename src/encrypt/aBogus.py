from random import Random
from time import time
from gmssl.sm3 import sm3_hash
from urllib.parse import quote, urlencode
from src.custom import USERAGENT

__all__ = ["ABogus", "DEFAULT_BROWSER_INFO"]
ALPHABETS: dict[str, str] = {
    "s3": "ckdp1h4ZKsUB80/Mfvw36XIgR25+WQAlEi7NLboqYTOPuzmFjJnryx9HVGDaStCe",
    "s4": "Dkdpgh2ZmsQB80/MfvV36XI1R45-WUAlEixNLwoqYTOPuzKFjJnry79HbGcaStCe",
}
SALT = "dhzx"
HEADER_MAGIC: tuple[int, int] = (3, 82)
SDK_VERSION: tuple[int, int, int, int] = (1, 0, 1, 0)
PAYLOAD_KEY = 211
FORTNIGHT_EPOCH_MS = 1721836800000
PAGE_ID = 6241
AID = 6383
NOISE_MASKS: tuple[int, int, int] = (145, 66, 44)
DATA_MASKS: tuple[int, int, int] = (110, 189, 211)
FIELD_ORDER: tuple[str, ...] = (
    "L34",
    "L44",
    "L56",
    "L61",
    "L73",
    "L29",
    "L70",
    "L45",
    "L35",
    "L49",
    "L38",
    "L66",
    "L51",
    "L68",
    "L28",
    "L48",
    "L64",
    "L47",
    "L30",
    "L71",
    "L26",
    "L55",
    "L31",
    "L69",
    "L59",
    "L40",
    "L62",
    "L63",
    "L27",
    "L72",
    "L41",
    "L74",
    "L57",
    "L52",
    "L42",
    "L39",
    "L33",
    "L67",
    "L53",
    "L43",
    "L65",
    "L46",
    "L36",
    "L24",
    "L60",
    "L32",
    "L79",
    "L80",
    "L84",
    "L85",
)
CANARIES: tuple[tuple[int, int, int], ...] = ((3, 11, 12), (4, 8, 9), (5, 12, 13))


class DigestChain:
    """一条哈希链的三字节写入位置：slots 为 FIELD_ORDER 名称，
    indices 为直接写入的两个摘要下标，canary 为哨兵三元组"""

    __slots__ = ("slots", "indices", "canary")

    def __init__(
        self,
        slots: tuple[str, str, str],
        indices: tuple[int, int],
        canary: tuple[int, int, int],
    ):
        self.slots = slots
        self.indices = indices
        self.canary = canary


DIGEST_CHAINS: dict[str, DigestChain] = {
    "query": DigestChain(("L48", "L49", "L51"), (9, 18), CANARIES[0]),
    "body": DigestChain(("L52", "L53", "L55"), (10, 19), CANARIES[1]),
    "user_agent": DigestChain(("L56", "L57", "L59"), (11, 21), CANARIES[2]),
}
ENV_FLAGS = 69
DETECT_FLAGS = 8
NR_FLAGS = 1
NR_TAG: tuple[int, int, int, int] = (1, 1, 1, 0)
TRIPWIRE_LOCKED = 3
CALL_BUCKET = 6
DEFAULT_BROWSER_INFO = "1536|742|1536|864|1536|864|1536|864|Win32"
_HEADER_NOISE_BANDS: dict[str, int] = {
    "chrome": 0,
    "firefox": 40,
    "safari": 81,
    "edge": 125,
    "huawei": 170,
    "other": 210,
}
_TRIPWIRE_SET = 178
_TRIPWIRE_FREE = 77


def _family_of(user_agent: str) -> str:
    """fn143 依据 User-Agent 选择的家族分桶。

    顺序很重要：Edge 与华为浏览器均包含 "Chrome"，Chrome 又包含
    "Safari"，SDK 先检测特定名称再检测通用名称
    """
    ua = user_agent.lower()
    for name in ("edg", "huawei", "firefox", "chrome", "safari"):
        if name in ua:
            return {"edg": "edge"}.get(name, name)
    return "other"


def _header_noise(user_agent: str, rng: Random) -> int:
    """fn143：伪装成噪声的浏览器家族报告"""
    base = _HEADER_NOISE_BANDS.get(_family_of(user_agent), _HEADER_NOISE_BANDS["other"])
    return base + int(rng.random() * 40) & 255


def _probe_noise(rng: Random) -> int:
    """fn144：超过 109 时强制为奇数，因此 110..240 中有一半不可达"""
    value = int(rng.random() * 240)
    return value + value % 2 + 1 if value > 109 else value


def _tripwire_noise(rng: Random) -> int:
    """fn145："绊线全部存在且已锁定"，叠加真实噪声"""
    return int(rng.random() * 255) & _TRIPWIRE_FREE | _TRIPWIRE_SET


def _mask_pair(
    pair: tuple[int, int],
    rng: Random,
    *,
    low: int | None = None,
    high: int | None = None,
) -> list[int]:
    """把两个字节摊到四个字节上，另一半填噪声。

    每个输出字节的一半来自载荷（掩码 0xAA/0x55 交替），一半来自噪声。
    low 与 high 允许调用方提供环境报告值；缺省时为 SDK 的普通噪声抽样
    """
    noise = int(rng.random() * 65535)
    low = noise & 255 if low is None else low & 255
    high = noise >> 8 & 255 if high is None else high & 255
    return [
        low & 170 | pair[0] & 85,
        low & 85 | pair[0] & 170,
        high & 170 | pair[1] & 85,
        high & 85 | pair[1] & 170,
    ]


def _expand_noise(body: bytes, rng: Random) -> bytes:
    """三个数据字节与一个噪声字节混成四个载体字节，
    第四个字节恰好收集前三个让出的比特"""
    out = bytearray()
    for offset in range(0, len(body), 3):
        group = body[offset : offset + 3]
        if len(group) < 3:
            out.append(group[0])
            if len(group) > 1 and group[1]:
                out.append(group[1])
            continue
        noise = int(rng.random() * 1000) & 255
        out.extend(
            (
                noise & mask | byte & data
                for mask, data, byte in zip(NOISE_MASKS, DATA_MASKS, group, strict=True)
            )
        )
        out.append(
            group[0] & NOISE_MASKS[0]
            | group[1] & NOISE_MASKS[1]
            | group[2] & NOISE_MASKS[2]
        )
    return bytes(out)


def js_bytes(text: str) -> bytes:
    """按 SDK 的 charCodeAt 规则把字符串转为字节。

    非 UTF-8：fn139 逐个读取 UTF-16 码元，低于 U+0100 输出一字节，
    高于则输出两个大端字节——汉字为两字节而 UTF-8 为三字节。
    几何信息长度受校验和覆盖，此处编码错误会使整个签名失效
    """
    out = bytearray()
    units = text.encode("utf-16-le")
    for index in range(0, len(units), 2):
        code = units[index] | units[index + 1] << 8
        if code & 65280:
            out.append(code >> 8)
        out.append(code & 255)
    return bytes(out)


def _le_bytes(value: int, count: int) -> list[int]:
    """value 的 count 个小端字节"""
    return [value >> 8 * index & 255 for index in range(count)]


def canary(digest: list[int], offset: int, sentinel: int, fallback: int) -> int:
    """digest[offset:] 起第一个不等于 sentinel 的字节"""
    for byte in digest[offset:]:
        if byte != sentinel:
            return byte
    return fallback


def sm3_to_array(data: str | bytes | list[int]) -> list[int]:
    raw = data.encode("utf-8") if isinstance(data, str) else bytes(data)
    return list(bytes.fromhex(sm3_hash(list(raw))))


def digest_of(text: str) -> list[int]:
    """SM3(SM3(text + SALT))，共 32 个整数"""
    return sm3_to_array(sm3_to_array(text + SALT))


def user_agent_digest(user_agent: str) -> list[int]:
    """第三条链：RC4 加密 User-Agent，base64 编码后做一次 SM3。

    与另两条链不同仅哈希一次；RC4 密钥由环境探针值构成，同一环境恒定
    """
    key = bytes((ENV_FLAGS // 256, ENV_FLAGS % 256, DETECT_FLAGS % 256))
    sealed = rc4(key, bytes((byte & 255 for byte in js_bytes(user_agent.strip()))))
    return sm3_to_array(encode_base64(sealed, "s3"))


def chain_bytes(chain: DigestChain, digest: list[int]) -> tuple[int, int, int]:
    """给定该链自身的摘要，返回该链贡献的三个字节"""
    first, second = chain.indices
    return (digest[first], digest[second], canary(digest, *chain.canary))


def rc4(key: bytes, data: bytes) -> bytes:
    """SDK 的 RC4，并非标准 RC4：S 盒降序初始化，密钥调度使用乘法"""
    box = [0] * 256
    for box_index in range(256):
        box[255 - box_index] = box_index
    swap_index = 0
    for box_index in range(256):
        swap_index = (
            swap_index * box[box_index] + swap_index + key[box_index % len(key)]
        ) % 256
        box[box_index], box[swap_index] = (box[swap_index], box[box_index])
    out = bytearray(len(data))
    box_index = swap_index = 0
    for index, byte in enumerate(data):
        box_index = (box_index + 1) % 256
        swap_index = (swap_index + box[box_index]) % 256
        box[box_index], box[swap_index] = (box[swap_index], box[box_index])
        out[index] = byte ^ box[(box[box_index] + box[swap_index]) % 256]
    return bytes(out)


def encode_base64(data: bytes, alphabet: str = "s4") -> str:
    """SDK 字母表上的 base64 编码，字面量 "=" 填充"""
    table = ALPHABETS[alphabet]
    out: list[str] = []
    for offset in range(0, len(data), 3):
        chunk = data[offset : offset + 3]
        block = int.from_bytes(chunk + b"\x00" * (3 - len(chunk)), "big")
        digits = [block >> shift & 63 for shift in (18, 12, 6, 0)]
        out.extend((table[digit] for digit in digits[: len(chunk) + 1]))
    out.append("=" * ((4 - len(out) % 4) % 4))
    return "".join(out)


class ABogus:
    """为单一浏览器身份计算 a_bogus。

    除配置外无状态、开销极小。user_agent 必须与请求实际发送的
    User-Agent 一致，签名中的第三条摘要链会与其绑定
    """

    def __init__(
        self,
        user_agent: str = USERAGENT,
        platform: str | None = None,
        *,
        browser_info: str | None = None,
        page_id: int = PAGE_ID,
        aid: int = AID,
        rng: Random | None = None,
    ) -> None:
        self.user_agent = user_agent
        self.browser_info = browser_info or DEFAULT_BROWSER_INFO.rsplit("|", 1)[
            0
        ] + "|" + (platform or "Win32")
        self.page_id = page_id
        self.aid = aid
        self._rng = rng or Random()

    def _fields(self, query: str, body: str, now_ms: int) -> dict[str, int]:
        """五十个标量字段，名称与离线解码器打印的一致"""
        digests = {
            "query": digest_of(query),
            "body": digest_of(body),
            "user_agent": user_agent_digest(self.user_agent),
        }
        ink = now_ms - 1
        fortnights = (now_ms - FORTNIGHT_EPOCH_MS) // (1000 * 60 * 60 * 24 * 14)
        info_bytes = js_bytes(self.browser_info)
        tail_bytes = js_bytes(f"{now_ms + 3 & 255},")
        fields: dict[str, int] = {
            "L24": 41,
            "L26": fortnights,
            "L27": CALL_BUCKET,
            "L28": 3,
            "L35": ENV_FLAGS & 255,
            "L36": ENV_FLAGS // 256 & 255,
            "L38": NR_FLAGS & 255,
            "L39": NR_FLAGS >> 8 & 255,
            "L66": TRIPWIRE_LOCKED,
            "L79": len(info_bytes) & 255,
            "L80": len(info_bytes) >> 8 & 255,
            "L84": len(tail_bytes) & 255,
            "L85": len(tail_bytes) >> 8 & 255,
        }
        for index, byte in enumerate(_le_bytes(now_ms, 6)):
            fields[f"L{29 + index}"] = byte
        for index, byte in enumerate(_le_bytes(DETECT_FLAGS, 4)):
            fields[f"L{44 + index}"] = byte
        for index, byte in enumerate(NR_TAG):
            fields[f"L{40 + index}"] = byte
        for index, byte in enumerate(_le_bytes(ink, 6)):
            fields[f"L{60 + index}"] = byte
        for index, byte in enumerate(_le_bytes(self.page_id, 4)):
            fields[f"L{67 + index}"] = byte
        for index, byte in enumerate(_le_bytes(self.aid, 4)):
            fields[f"L{71 + index}"] = byte
        for name, chain in DIGEST_CHAINS.items():
            written = chain_bytes(chain, digests[name])
            for slot, value in zip(chain.slots, written, strict=True):
                fields[slot] = value
        return fields

    def get_value(
        self,
        query: dict | str,
        method: str = "GET",
        *,
        body: str = "",
        content_type: str = "",
        now_ms: int | None = None,
    ) -> str:
        """计算一次请求的 a_bogus 值。

        Args:
            query: 即将发送的 query 字符串，不含 a_bogus 本身。
            body: POST 请求体字符串，GET 留空；body 参与哈希，
                签名时为空而实际发送非空即错误签名。
            content_type: 仅为一条规则存在：请求为 multipart/form-data
                时 SDK 在哈希前置空 body（彼时 body 是 FormData 而非字符串）。
            now_ms: 毫秒时钟，测试时可固定。

        Returns:
            a_bogus 字符串（未做 URL 百分号编码）。

        Note:
            本代算法不对 HTTP 方法做哈希，仅哈希 query 与 body。
        """
        if isinstance(query, dict):
            query = urlencode(query, quote_via=quote)
        if "multipart/form-data" in content_type.lower():
            body = ""
        now = now_ms if now_ms is not None else int(time() * 1000)
        if now < FORTNIGHT_EPOCH_MS:
            raise ValueError(f"clock is before the a_bogus epoch: {now}")
        fields = self._fields(query, body, now)
        version = _mask_pair(SDK_VERSION[:2], self._rng) + _mask_pair(
            SDK_VERSION[2:],
            self._rng,
            low=_probe_noise(self._rng),
            high=_tripwire_noise(self._rng),
        )
        checksum = 0
        for byte in version:
            checksum ^= byte
        for name in FIELD_ORDER:
            checksum ^= fields[name]
        body_bytes = bytes((fields[name] for name in FIELD_ORDER))
        body_bytes += js_bytes(self.browser_info)
        body_bytes += js_bytes(f"{now + 3 & 255},")
        body_bytes += bytes((checksum,))
        header = bytes(
            _mask_pair(
                HEADER_MAGIC, self._rng, high=_header_noise(self.user_agent, self._rng)
            )
        )
        frame = _expand_noise(body_bytes, self._rng)
        sealed = rc4(bytes((PAYLOAD_KEY,)), bytes(version) + frame)
        return encode_base64(header + sealed, "s4")
