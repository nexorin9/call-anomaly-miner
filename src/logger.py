"""日志记录模块"""
import logging
import sys
from pathlib import Path
from typing import Optional
from datetime import datetime


# 默认日志格式
DEFAULT_FORMAT = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
DEFAULT_DATE_FORMAT = '%Y-%m-%d %H:%M:%S'

# 日志级别映射
LOG_LEVELS = {
    'DEBUG': logging.DEBUG,
    'INFO': logging.INFO,
    'WARNING': logging.WARNING,
    'ERROR': logging.ERROR,
    'CRITICAL': logging.CRITICAL
}


class Logger:
    """日志记录器封装类"""

    def __init__(self, name: str = 'call-anomaly-miner',
                 log_level: str = 'INFO',
                 log_file: Optional[str] = None,
                 log_dir: Optional[str] = None):
        """初始化日志记录器

        Args:
            name: 日志记录器名称
            log_level: 日志级别 (DEBUG, INFO, WARNING, ERROR, CRITICAL)
            log_file: 日志文件路径（可选）
            log_dir: 日志目录（如果指定，则在次目录下创建带时间戳的日志文件）
        """
        self.name = name
        self.log_level = log_level.upper()
        self.log_file = log_file
        self.log_dir = log_dir

        # 确定日志级别
        level = LOG_LEVELS.get(self.log_level, logging.INFO)

        # 创建logger
        self.logger = logging.getLogger(name)
        self.logger.setLevel(level)

        # 避免重复添加handler
        if self.logger.handlers:
            return

        # 创建格式化器
        formatter = logging.Formatter(DEFAULT_FORMAT, DEFAULT_DATE_FORMAT)

        # 控制台handler
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(level)
        console_handler.setFormatter(formatter)
        self.logger.addHandler(console_handler)

        # 文件handler
        if self.log_dir:
            self._setup_file_handler(formatter, level)
        elif self.log_file:
            self._setup_single_file_handler(log_file, formatter, level)

    def _setup_file_handler(self, formatter: logging.Formatter, level: int):
        """设置带时间戳的日志文件handler

        Args:
            formatter: 格式化器
            level: 日志级别
        """
        log_dir = Path(self.log_dir)
        log_dir.mkdir(parents=True, exist_ok=True)

        # 生成带时间戳的日志文件名
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        log_file = log_dir / f"call-anomaly-miner_{timestamp}.log"

        file_handler = logging.FileHandler(log_file, encoding='utf-8')
        file_handler.setLevel(level)
        file_handler.setFormatter(formatter)
        self.logger.addHandler(file_handler)

        # 记录实际使用的日志文件路径
        self.log_file = str(log_file)

    def _setup_single_file_handler(self, log_file: str,
                                   formatter: logging.Formatter,
                                   level: int):
        """设置单一日志文件handler

        Args:
            log_file: 日志文件路径
            formatter: 格式化器
            level: 日志级别
        """
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)

        file_handler = logging.FileHandler(log_file, encoding='utf-8')
        file_handler.setLevel(level)
        file_handler.setFormatter(formatter)
        self.logger.addHandler(file_handler)

    def debug(self, msg: str, *args, **kwargs):
        """记录DEBUG级别日志"""
        self.logger.debug(msg, *args, **kwargs)

    def info(self, msg: str, *args, **kwargs):
        """记录INFO级别日志"""
        self.logger.info(msg, *args, **kwargs)

    def warning(self, msg: str, *args, **kwargs):
        """记录WARNING级别日志"""
        self.logger.warning(msg, *args, **kwargs)

    def error(self, msg: str, *args, **kwargs):
        """记录ERROR级别日志"""
        self.logger.error(msg, *args, **kwargs)

    def critical(self, msg: str, *args, **kwargs):
        """记录CRITICAL级别日志"""
        self.logger.critical(msg, *args, **kwargs)

    def exception(self, msg: str, *args, **kwargs):
        """记录异常信息（包含堆栈跟踪）"""
        self.logger.exception(msg, *args, **kwargs)

    @property
    def log_file_path(self) -> Optional[str]:
        """获取日志文件路径"""
        return self.log_file


# 全局logger实例
_global_logger: Optional[Logger] = None


def get_logger(name: str = 'call-anomaly-miner',
               log_level: str = 'INFO',
               log_file: Optional[str] = None,
               log_dir: Optional[str] = None) -> Logger:
    """获取全局logger实例（单例模式）

    Args:
        name: 日志记录器名称
        log_level: 日志级别
        log_file: 日志文件路径
        log_dir: 日志目录

    Returns:
        Logger实例
    """
    global _global_logger

    if _global_logger is None:
        _global_logger = Logger(name, log_level, log_file, log_dir)

    return _global_logger


def reset_logger():
    """重置全局logger实例（用于测试或重新初始化）"""
    global _global_logger
    _global_logger = None


def setup_logger(log_level: str = 'INFO',
                 log_file: Optional[str] = None,
                 log_dir: Optional[str] = None) -> Logger:
    """设置并返回全局logger

    Args:
        log_level: 日志级别
        log_file: 日志文件路径
        log_dir: 日志目录

    Returns:
        Logger实例
    """
    global _global_logger
    _global_logger = Logger('call-anomaly-miner', log_level, log_file, log_dir)
    return _global_logger


class LogContext:
    """日志上下文管理器，用于临时修改日志级别"""

    def __init__(self, logger: Logger, level: str):
        """初始化

        Args:
            logger: Logger实例
            level: 临时日志级别
        """
        self.logger = logger
        self.new_level = level.upper()
        self.old_level = None

    def __enter__(self):
        self.old_level = self.logger.logger.level
        self.logger.logger.setLevel(LOG_LEVELS.get(self.new_level, logging.INFO))
        return self.logger

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.logger.logger.setLevel(self.old_level)
        return False


# 便捷函数
def log_debug(msg: str, *args, **kwargs):
    """记录DEBUG日志"""
    get_logger().debug(msg, *args, **kwargs)


def log_info(msg: str, *args, **kwargs):
    """记录INFO日志"""
    get_logger().info(msg, *args, **kwargs)


def log_warning(msg: str, *args, **kwargs):
    """记录WARNING日志"""
    get_logger().warning(msg, *args, **kwargs)


def log_error(msg: str, *args, **kwargs):
    """记录ERROR日志"""
    get_logger().error(msg, *args, **kwargs)


def log_critical(msg: str, *args, **kwargs):
    """记录CRITICAL日志"""
    get_logger().critical(msg, *args, **kwargs)


def log_exception(msg: str, *args, **kwargs):
    """记录异常日志"""
    get_logger().exception(msg, *args, **kwargs)


if __name__ == "__main__":
    # 演示用法
    logger = setup_logger(log_level='DEBUG', log_dir='../logs')

    logger.debug("这是DEBUG级别日志")
    logger.info("这是INFO级别日志")
    logger.warning("这是WARNING级别日志")
    logger.error("这是ERROR级别日志")
    logger.critical("这是CRITICAL级别日志")

    print(f"\n日志文件路径: {logger.log_file_path}")