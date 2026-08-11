"""
工具函数模块
提供通用的工具函数
"""

import time
import logging
import json
import socket
from typing import Any, Dict, List, Optional, Union
from datetime import datetime
from colorama import init, Fore, Style

# 初始化colorama
init(autoreset=True)


class ColoredFormatter(logging.Formatter):
    """彩色日志格式化器"""
    
    COLORS = {
        'DEBUG': Fore.CYAN,
        'INFO': Fore.GREEN,
        'WARNING': Fore.YELLOW,
        'ERROR': Fore.RED,
        'CRITICAL': Fore.RED + Style.BRIGHT,
    }
    
    def format(self, record):
        log_color = self.COLORS.get(record.levelname, '')
        record.levelname = f"{log_color}{record.levelname}{Style.RESET_ALL}"
        return super().format(record)


def setup_logging(level: str = "INFO", console_output: bool = True, 
                 file_output: bool = False, filename: str = None) -> logging.Logger:
    """设置日志配置"""
    
    # 创建日志器
    logger = logging.getLogger()
    logger.setLevel(getattr(logging, level.upper()))
    
    # 清除现有处理器
    logger.handlers.clear()
    
    # 控制台输出
    if console_output:
        console_handler = logging.StreamHandler()
        console_handler.setLevel(logging.INFO)
        
        # 创建彩色格式化器
        console_formatter = ColoredFormatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        console_handler.setFormatter(console_formatter)
        logger.addHandler(console_handler)
    
    # 文件输出
    if file_output:
        if filename is None:
            filename = f"104_server_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
        
        file_handler = logging.FileHandler(filename, encoding='utf-8')
        file_handler.setLevel(logging.DEBUG)
        
        file_formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(filename)s:%(lineno)d - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        file_handler.setFormatter(file_formatter)
        logger.addHandler(file_handler)
    
    return logger


def format_bytes(bytes_value: int) -> str:
    """格式化字节数"""
    if bytes_value < 1024:
        return f"{bytes_value} B"
    elif bytes_value < 1024 * 1024:
        return f"{bytes_value / 1024:.2f} KB"
    elif bytes_value < 1024 * 1024 * 1024:
        return f"{bytes_value / (1024 * 1024):.2f} MB"
    else:
        return f"{bytes_value / (1024 * 1024 * 1024):.2f} GB"


def format_duration(seconds: float) -> str:
    """格式化时长"""
    if seconds < 60:
        return f"{seconds:.2f}秒"
    elif seconds < 3600:
        minutes = int(seconds // 60)
        secs = seconds % 60
        return f"{minutes}分{secs:.2f}秒"
    else:
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = seconds % 60
        return f"{hours}小时{minutes}分{secs:.2f}秒"


def is_port_available(port: int, host: str = '0.0.0.0') -> bool:
    """检查端口是否可用"""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind((host, port))
            return True
    except OSError:
        return False


def find_available_port(start_port: int = 2404, max_attempts: int = 100) -> int:
    """查找可用端口"""
    for port in range(start_port, start_port + max_attempts):
        if is_port_available(port):
            return port
    raise RuntimeError(f"在 {start_port}-{start_port + max_attempts} 范围内未找到可用端口")


def validate_ip_address(ip: str) -> bool:
    """验证IP地址格式"""
    try:
        socket.inet_aton(ip)
        return True
    except socket.error:
        return False


def create_progress_bar(current: int, total: int, width: int = 50) -> str:
    """创建进度条"""
    if total == 0:
        return "[" + "=" * width + "]"
    
    progress = current / total
    filled_width = int(width * progress)
    
    bar = "=" * filled_width + "-" * (width - filled_width)
    percentage = progress * 100
    
    return f"[{bar}] {percentage:.1f}% ({current}/{total})"


def print_test_header(test_name: str):
    """打印测试标题"""
    print(f"\n{Fore.CYAN}{'='*60}")
    print(f"{Fore.CYAN}测试: {test_name}")
    print(f"{Fore.CYAN}{'='*60}")


def print_test_result(result: Dict[str, Any]):
    """打印测试结果"""
    print(f"\n{Fore.GREEN}测试结果:")
    print(f"{Fore.YELLOW}  总消息数: {result['total_messages']}")
    print(f"{Fore.YELLOW}  成功消息数: {result['successful_messages']}")
    print(f"{Fore.YELLOW}  失败消息数: {result['failed_messages']}")
    print(f"{Fore.YELLOW}  成功率: {result['success_rate']:.2f}%")
    print(f"{Fore.YELLOW}  平均响应时间: {result['avg_response_time']:.3f}秒")
    print(f"{Fore.YELLOW}  最小响应时间: {result['min_response_time']:.3f}秒")
    print(f"{Fore.YELLOW}  最大响应时间: {result['max_response_time']:.3f}秒")
    print(f"{Fore.YELLOW}  吞吐量: {result['throughput']:.2f} 消息/秒")
    print(f"{Fore.YELLOW}  平均CPU使用率: {result['avg_cpu_usage']:.2f}%")
    print(f"{Fore.YELLOW}  最大CPU使用率: {result['max_cpu_usage']:.2f}%")
    print(f"{Fore.YELLOW}  平均内存使用率: {result['avg_memory_usage']:.2f}%")
    print(f"{Fore.YELLOW}  最大内存使用率: {result['max_memory_usage']:.2f}%")
    print(f"{Fore.YELLOW}  网络发送: {format_bytes(result['network_bytes_sent'])}")
    print(f"{Fore.YELLOW}  网络接收: {format_bytes(result['network_bytes_received'])}")


def save_config_to_file(config: Dict[str, Any], filename: str):
    """保存配置到文件"""
    try:
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(config, f, indent=2, ensure_ascii=False)
        print(f"{Fore.GREEN}配置已保存到: {filename}")
    except Exception as e:
        print(f"{Fore.RED}保存配置失败: {e}")


def load_config_from_file(filename: str) -> Dict[str, Any]:
    """从文件加载配置"""
    try:
        with open(filename, 'r', encoding='utf-8') as f:
            config = json.load(f)
        print(f"{Fore.GREEN}配置已从 {filename} 加载")
        return config
    except FileNotFoundError:
        print(f"{Fore.RED}配置文件不存在: {filename}")
        raise
    except json.JSONDecodeError as e:
        print(f"{Fore.RED}配置文件格式错误: {e}")
        raise
    except Exception as e:
        print(f"{Fore.RED}加载配置失败: {e}")
        raise


def create_sample_config() -> Dict[str, Any]:
    """创建示例配置"""
    return {
        "server": {
            "host": "0.0.0.0",
            "port": 2404,
            "common_address": 1,
            "test_mode": True
        },
        "points": {
            "telemetry": [
                {
                    "address": 1638401,
                    "name": "温度1",
                    "type": "float",
                    "unit": "°C",
                    "min_value": -50.0,
                    "max_value": 150.0,
                    "initial_value": 25.0,
                    "simulate": True,
                    "change_rate": 0.1
                },
                {
                    "address": 1638402,
                    "name": "压力1",
                    "type": "float",
                    "unit": "MPa",
                    "min_value": 0.0,
                    "max_value": 10.0,
                    "initial_value": 2.5,
                    "simulate": True,
                    "change_rate": 0.05
                },
                {
                    "address": 1638403,
                    "name": "流量1",
                    "type": "float",
                    "unit": "m³/h",
                    "min_value": 0.0,
                    "max_value": 1000.0,
                    "initial_value": 500.0,
                    "simulate": True,
                    "change_rate": 1.0
                }
            ],
            "teleindication": [
                {
                    "address": 1638401,
                    "name": "泵1运行状态",
                    "type": "single",
                    "initial_value": False,
                    "simulate": True,
                    "change_interval": 30
                },
                {
                    "address": 1638402,
                    "name": "阀门1状态",
                    "type": "single",
                    "initial_value": True,
                    "simulate": True,
                    "change_interval": 45
                },
                {
                    "address": 1638403,
                    "name": "故障报警",
                    "type": "single",
                    "initial_value": False,
                    "simulate": True,
                    "change_interval": 60
                }
            ],
            "telecontrol": [
                {
                    "address": 1638401,
                    "name": "泵1启停控制",
                    "type": "single",
                    "command_timeout": 5
                },
                {
                    "address": 1638402,
                    "name": "阀门1控制",
                    "type": "single",
                    "command_timeout": 5
                }
            ]
        }
    }


def get_system_info() -> Dict[str, Any]:
    """获取系统信息"""
    import platform
    import psutil
    
    return {
        'platform': platform.platform(),
        'python_version': platform.python_version(),
        'cpu_count': psutil.cpu_count(),
        'memory_total': psutil.virtual_memory().total,
        'memory_available': psutil.virtual_memory().available,
        'disk_usage': psutil.disk_usage('/').percent
    }


def monitor_network_traffic(interface: str = None, interval: float = 1.0) -> Dict[str, float]:
    """监控网络流量"""
    import psutil
    
    try:
        if interface:
            # 指定网络接口
            net_io = psutil.net_io_counters(pernic=True).get(interface)
        else:
            # 所有网络接口
            net_io = psutil.net_io_counters()
        
        if net_io:
            return {
                'bytes_sent': net_io.bytes_sent,
                'bytes_recv': net_io.bytes_recv,
                'packets_sent': net_io.packets_sent,
                'packets_recv': net_io.packets_recv,
                'errors_in': net_io.errin,
                'errors_out': net_io.errout,
                'drop_in': net_io.dropin,
                'drop_out': net_io.dropout
            }
        else:
            return {}
            
    except Exception as e:
        print(f"{Fore.RED}监控网络流量失败: {e}")
        return {}


def calculate_statistics(values: List[float]) -> Dict[str, float]:
    """计算统计信息"""
    if not values:
        return {}
    
    sorted_values = sorted(values)
    n = len(values)
    
    return {
        'count': n,
        'min': min(values),
        'max': max(values),
        'mean': sum(values) / n,
        'median': sorted_values[n // 2] if n % 2 == 1 else (sorted_values[n // 2 - 1] + sorted_values[n // 2]) / 2,
        'std_dev': (sum((x - sum(values) / n) ** 2 for x in values) / n) ** 0.5 if n > 0 else 0,
        'percentile_95': sorted_values[int(n * 0.95)] if n > 0 else 0,
        'percentile_99': sorted_values[int(n * 0.99)] if n > 0 else 0
    }


def format_timestamp(timestamp: float) -> str:
    """格式化时间戳"""
    return datetime.fromtimestamp(timestamp).strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]


def create_test_report(results: List[Dict[str, Any]], filename: str = None):
    """创建测试报告"""
    if filename is None:
        filename = f"test_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    
    report = {
        'report_time': datetime.now().isoformat(),
        'system_info': get_system_info(),
        'test_results': results,
        'summary': {
            'total_tests': len(results),
            'total_messages': sum(r['total_messages'] for r in results),
            'total_successful': sum(r['successful_messages'] for r in results),
            'total_failed': sum(r['failed_messages'] for r in results),
            'avg_success_rate': sum(r['success_rate'] for r in results) / len(results) if results else 0,
            'avg_response_time': sum(r['avg_response_time'] for r in results) / len(results) if results else 0,
            'avg_throughput': sum(r['throughput'] for r in results) / len(results) if results else 0
        }
    }
    
    try:
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
        print(f"{Fore.GREEN}测试报告已保存到: {filename}")
    except Exception as e:
        print(f"{Fore.RED}保存测试报告失败: {e}")


class Timer:
    """计时器工具类"""
    
    def __init__(self):
        self.start_time = None
        self.end_time = None
    
    def start(self):
        """开始计时"""
        self.start_time = time.time()
    
    def stop(self):
        """停止计时"""
        self.end_time = time.time()
    
    def elapsed(self) -> float:
        """获取经过的时间"""
        if self.start_time is None:
            return 0.0
        end_time = self.end_time or time.time()
        return end_time - self.start_time
    
    def __enter__(self):
        self.start()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.stop()
        print(f"{Fore.CYAN}耗时: {self.elapsed():.3f}秒")


class RateLimiter:
    """速率限制器"""
    
    def __init__(self, rate: float, period: float = 1.0):
        self.rate = rate  # 每period秒内的请求数
        self.period = period
        self.allowance = rate
        self.last_check = time.time()
    
    def acquire(self) -> bool:
        """获取许可"""
        current_time = time.time()
        time_passed = current_time - self.last_check
        
        # 补充许可
        self.allowance += time_passed * (self.rate / self.period)
        
        # 不超过最大许可数
        if self.allowance > self.rate:
            self.allowance = self.rate
        
        self.last_check = current_time
        
        if self.allowance >= 1.0:
            self.allowance -= 1.0
            return True
        else:
            return False
    
    def wait(self):
        """等待直到获取许可"""
        while not self.acquire():
            time.sleep(0.01)