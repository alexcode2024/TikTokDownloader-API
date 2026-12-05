from json import dump, load
from json.decoder import JSONDecodeError
from platform import system
from shutil import move
from types import SimpleNamespace
from typing import TYPE_CHECKING
import os

from dotenv import load_dotenv

from ..custom import USERAGENT
from ..translation import _
from ..tools import cookie_str_to_dict

if TYPE_CHECKING:
    from pathlib import Path

    from ..tools import ColorfulConsole

__all__ = ["Settings"]


class Settings:
    encode = "UTF-8-SIG" if system() == "Windows" else "UTF-8"
    default = {
        "accounts_urls": [
            {
                "mark": "",
                "url": "",
                "tab": "",
                "earliest": "",
                "latest": "",
                "enable": True,
            },
        ],
        "accounts_urls_tiktok": [
            {
                "mark": "",
                "url": "",
                "tab": "",
                "earliest": "",
                "latest": "",
                "enable": True,
            },
        ],
        "mix_urls": [
            {
                "mark": "",
                "url": "",
                "enable": True,
            },
        ],
        "mix_urls_tiktok": [
            {
                "mark": "",
                "url": "",
                "enable": True,
            },
        ],
        "owner_url": {
            "mark": "",
            "url": "",
            "uid": "",
            "sec_uid": "",
            "nickname": "",
        },
        "owner_url_tiktok": None,
        "root": "",
        "folder_name": "Download",
        "name_format": "create_time type nickname desc",
        "desc_length": 64,
        "name_length": 128,
        "date_format": "%Y-%m-%d %H:%M:%S",
        "split": "-",
        "folder_mode": False,
        "music": False,
        "truncate": 50,
        "storage_format": "",
        "cookie": "",
        "cookie_tiktok": "",
        "dynamic_cover": False,
        "static_cover": False,
        "proxy": "",
        "proxy_tiktok": "",
        "twc_tiktok": "",
        "download": True,
        "max_size": 0,
        "chunk": 1024 * 1024 * 2,  # 每次从服务器接收的数据块大小
        "timeout": 10,
        "max_retry": 5,  # 重试最大次数
        "max_pages": 0,
        "run_command": "",
        "ffmpeg": "",
        "live_qualities": "",
        "douyin_platform": True,
        "tiktok_platform": True,
        "browser_info": {
            "User-Agent": USERAGENT,
            "pc_libra_divert": "Windows",
            "browser_language": "zh-CN",
            "browser_platform": "Win32",
            "browser_name": "Chrome",
            "browser_version": "139.0.0.0",
            "engine_name": "Blink",
            "engine_version": "139.0.0.0",
            "os_name": "Windows",
            "os_version": "10",
            "webid": "",
        },
        "browser_info_tiktok": {
            "User-Agent": USERAGENT,
            "app_language": "zh-Hans",
            "browser_language": "zh-CN",
            "browser_name": "Mozilla",
            "browser_platform": "Win32",
            "browser_version": "5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36",
            "language": "zh-Hans",
            "os": "windows",
            "priority_region": "CN",
            "region": "US",
            "tz_name": "Asia/Shanghai",
            "webcast_language": "zh-Hans",
            "device_id": "",
        },
    }  # 默认配置
    rename_params = (
        (
            "default_mode",
            "run_command",
            "",
        ),
        (
            "update_cookie",
            "douyin_platform",
            True,
        ),
        (
            "update_cookie_tiktok",
            "tiktok_platform",
            True,
        ),
        (
            "original_cover",
            "static_cover",
            False,
        ),
    )  # 兼容旧版本配置文件

    def __init__(self, root: "Path", console: "ColorfulConsole"):
        self.root = root
        self.file = "settings.json"
        self.path = root.joinpath(self.file)  # 配置文件
        self.console = console
        # .env 文件路径：项目根目录
        self.env_file = root.parent.joinpath(".env")
        # 加载 .env 文件
        load_dotenv(self.env_file)

    def __create(self) -> dict:
        """创建默认配置文件"""
        with self.path.open("w", encoding=self.encode) as f:
            dump(self.default, f, indent=4, ensure_ascii=False)
        self.console.info(
            _(
                "创建默认配置文件 settings.json 成功！\n"
                "请参考项目文档的快速入门部分，设置 Cookie 后重新运行程序！\n"
                "建议根据实际使用需求修改配置文件 settings.json！\n"
            ),
        )
        return self.default.copy()

    def read(self) -> dict:
        """读取配置文件，如果没有配置文件，则生成配置文件"""
        self.compatible()
        try:
            if self.path.exists():
                with self.path.open("r", encoding=self.encode) as f:
                    return self.__check(load(f))
            return self.__check(self.__create())
        except JSONDecodeError:
            self.console.error(
                _("配置文件 settings.json 格式错误，请检查 JSON 格式！"),
            )
            return self.default  # 读取配置文件发生错误时返回空配置

    def __check(self, data: dict) -> dict:
        data = self.__compatible_with_old_settings(data)
        update = False
        for i, j in self.default.items():
            if i not in data:
                data[i] = j
                update = True
                self.console.info(
                    _("配置文件 settings.json 缺少参数 {i}，已自动添加该参数！").format(
                        i=i
                    ),
                )
        if update:
            self.update(data)
        # 从cookies文件读取Cookie（如果settings.json中的cookie为空）
        data = self.__load_cookies_from_file(data)
        return data

    def update(self, settings: dict | SimpleNamespace):
        """更新配置文件"""
        with self.path.open("w", encoding=self.encode) as f:
            dump(
                settings if isinstance(settings, dict) else vars(settings),
                f,
                indent=4,
                ensure_ascii=False,
            )
        self.console.info(
            _("保存配置成功！"),
        )

    def __compatible_with_old_settings(
        self,
        data: dict,
    ) -> dict:
        """兼容旧版本配置文件"""
        for old, new_, default in self.rename_params:
            if old in data:
                self.console.info(
                    _(
                        "配置文件 {old} 参数已变更为 {new} 参数，请注意修改配置文件！"
                    ).format(old=old, new=new_),
                )
                data[new_] = data.get(
                    new_,
                    data.get(
                        old,
                        default,
                    ),
                )
        return data

    def compatible(self):
        if (
            old := self.root.parent.joinpath(self.file)
        ).exists() and not self.path.exists():
            move(old, self.path)
    
    def __load_cookies_from_file(self, data: dict) -> dict:
        """从 .env 文件读取 Cookie，优先使用环境变量中的 cookie"""
        cookie_status = {"success": False, "message": "", "source": ""}
        
        # 尝试从环境变量读取抖音 Cookie
        douyin_cookie = os.getenv("DOUYIN_COOKIE", "").strip()
        tiktok_cookie = os.getenv("TIKTOK_COOKIE", "").strip()
        
        # 处理抖音 Cookie
        if douyin_cookie:
            # 解析 cookie 字符串为字典
            cookie_dict = cookie_str_to_dict(douyin_cookie)
            
            if cookie_dict:
                # 优先使用环境变量中的 cookie，覆盖 settings.json 中的值
                cookie_str = "; ".join([f"{k}={v}" for k, v in cookie_dict.items()])
                data["cookie"] = cookie_str
                cookie_status["success"] = True
                cookie_status["message"] = _("已从 .env 文件读取抖音 Cookie 并应用到配置中")
                cookie_status["source"] = ".env"
                self.console.info(cookie_status["message"])
            else:
                cookie_status["message"] = _(".env 文件中 DOUYIN_COOKIE 格式无效，使用 settings.json 中的 Cookie")
                cookie_status["source"] = "settings.json"
                self.console.warning(cookie_status["message"])
        else:
            # 检查 .env 文件是否存在
            if self.env_file.exists():
                cookie_status["message"] = _(".env 文件存在但未配置 DOUYIN_COOKIE，使用 settings.json 中的 Cookie")
            else:
                cookie_status["message"] = _(".env 文件不存在，使用 settings.json 中的 Cookie")
            cookie_status["source"] = "settings.json"
        
        # 处理 TikTok Cookie
        if tiktok_cookie:
            cookie_dict_tiktok = cookie_str_to_dict(tiktok_cookie)
            if cookie_dict_tiktok:
                cookie_str_tiktok = "; ".join([f"{k}={v}" for k, v in cookie_dict_tiktok.items()])
                data["cookie_tiktok"] = cookie_str_tiktok
                self.console.info(_("已从 .env 文件读取 TikTok Cookie 并应用到配置中"))
        
        data["_cookie_status"] = cookie_status
        return data
