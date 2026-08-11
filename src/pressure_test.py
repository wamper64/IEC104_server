"""
压力测试模块
提供104协议服务端的压力测试功能
"""

import asyncio
import time
import threading
import logging
import psutil
import json
from typing import Dict, List, Optional, Callable, Any
from dataclasses import dataclass, asdict
from concurrent.futures import ThreadPoolExecutor
from queue import Queue, Empty

from .protocol import IEC104Protocol, ASDUType, APCIType
from .data_manager import DataManager

logger = logging.getLogger(__name__)


@dataclass
class TestConfig:
    """测试配置"""
    name: str
    client_count: int = 10
    test_duration: int = 60  # 测试持续时间（秒）
    message_interval: float = 1.0  # 消息发送间隔（秒）
    message_size: int = 64  # 消息大小（字节）
    concurrent_requests: int = 1  # 并发请求数
    ramp_up_time: int = 10  # 爬升时间（秒）
    
    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class TestResult:
    """测试结果"""
    config: TestConfig
    start_time: float
    end_time: float
    total_messages: int = 0
    successful_messages: int = 0
    failed_messages: int = 0
    response_times: List[float] = None
    errors: List[str] = None
    cpu_usage: List[float] = None
    memory_usage: List[float] = None
    network_bytes_sent: int = 0
    network_bytes_received: int = 0
    
    def __post_init__(self):
        if self.response_times is None:
            self.response_times = []
        if self.errors is None:
            self.errors = []
        if self.cpu_usage is None:
            self.cpu_usage = []
        if self.memory_usage is None:
            self.memory_usage = []
    
    def to_dict(self) -> Dict:
        return {
            'config': self.config.to_dict(),
            'start_time': self.start_time,
            'end_time': self.end_time,
            'duration': self.end_time - self.start_time,
            'total_messages': self.total_messages,
            'successful_messages': self.successful_messages,
            'failed_messages': self.failed_messages,
            'success_rate': (self.successful_messages / self.total_messages * 100) if self.total_messages > 0 else 0,
            'avg_response_time': sum(self.response_times) / len(self.response_times) if self.response_times else 0,
            'min_response_time': min(self.response_times) if self.response_times else 0,
            'max_response_time': max(self.response_times) if self.response_times else 0,
            'errors': self.errors,
            'avg_cpu_usage': sum(self.cpu_usage) / len(self.cpu_usage) if self.cpu_usage else 0,
            'max_cpu_usage': max(self.cpu_usage) if self.cpu_usage else 0,
            'avg_memory_usage': sum(self.memory_usage) / len(self.memory_usage) if self.memory_usage else 0,
            'max_memory_usage': max(self.memory_usage) if self.memory_usage else 0,
            'network_bytes_sent': self.network_bytes_sent,
            'network_bytes_received': self.network_bytes_received,
            'throughput': self.total_messages / (self.end_time - self.start_time) if self.end_time > self.start_time else 0
        }


class PressureTestClient:
    """压力测试客户端"""
    
    def __init__(self, client_id: str, host: str, port: int, 
                 config: TestConfig, result_queue: Queue):
        self.client_id = client_id
        self.host = host
        self.port = port
        self.config = config
        self.result_queue = result_queue
        
        self.reader: Optional[asyncio.StreamReader] = None
        self.writer: Optional[asyncio.StreamWriter] = None
        self.protocol = IEC104Protocol()
        
        self.stats = {
            'messages_sent': 0,
            'messages_received': 0,
            'errors': 0,
            'response_times': [],
            'connected': False,
            'start_time': 0,
            'end_time': 0
        }
    
    async def connect(self) -> bool:
        """连接到服务端"""
        try:
            self.reader, self.writer = await asyncio.open_connection(
                self.host, self.port
            )
            
            # 等待启动确认
            await self.wait_for_startdt()
            
            self.stats['connected'] = True
            self.stats['start_time'] = time.time()
            
            logger.info(f"客户端 {self.client_id} 连接成功")
            return True
            
        except Exception as e:
            logger.error(f"客户端 {self.client_id} 连接失败: {e}")
            self.stats['errors'] += 1
            return False
    
    async def wait_for_startdt(self):
        """等待启动数据传输确认"""
        try:
            data = await asyncio.wait_for(self.reader.read(1024), timeout=10.0)
            if data:
                frame = self.protocol.parse_frame(data)
                if self.protocol.is_u_format(frame.apci):
                    if frame.apci.control_field1 == 0x07:  # STARTDT
                        logger.debug(f"客户端 {self.client_id} 收到启动确认")
        except asyncio.TimeoutError:
            logger.warning(f"客户端 {self.client_id} 等待启动确认超时")
            raise
    
    async def send_test_message(self) -> bool:
        """发送测试消息"""
        if not self.stats['connected']:
            return False
        
        try:
            # 构建测试ASDU（总召唤命令）
            asdu = self.protocol.build_asdu(
                type_id=ASDUType.C_IC_NA_1.value,
                vsq=0x81,  # SQ=1, NUM=1
                cot=6,  # 激活
                common_address=1,
                data=bytes([0x14])  # 总召唤限定词
            )
            
            # 构建I格式帧
            frame_data = self.protocol.build_frame(
                asdu=asdu,
                frame_type=APCIType.I_FORMAT,
                send_seq=self.stats['messages_sent'] % 32768,
                recv_seq=0
            )
            
            # 发送消息
            start_time = time.time()
            self.writer.write(frame_data)
            await self.writer.drain()
            
            # 等待响应
            response_data = await asyncio.wait_for(
                self.reader.read(1024), 
                timeout=5.0
            )
            
            response_time = time.time() - start_time
            
            if response_data:
                self.stats['messages_received'] += 1
                self.stats['response_times'].append(response_time)
                
                # 发送结果到队列
                self.result_queue.put({
                    'client_id': self.client_id,
                    'timestamp': time.time(),
                    'response_time': response_time,
                    'success': True
                })
            
            self.stats['messages_sent'] += 1
            
            return True
            
        except Exception as e:
            self.stats['errors'] += 1
            logger.error(f"客户端 {self.client_id} 发送测试消息失败: {e}")
            
            # 发送错误结果到队列
            self.result_queue.put({
                'client_id': self.client_id,
                'timestamp': time.time(),
                'response_time': 0,
                'success': False,
                'error': str(e)
            })
            
            return False
    
    async def run_test(self):
        """运行测试"""
        if not await self.connect():
            return
        
        try:
            # 计算消息发送间隔
            interval = self.config.message_interval
            
            # 运行测试
            while time.time() - self.stats['start_time'] < self.config.test_duration:
                await self.send_test_message()
                await asyncio.sleep(interval)
                
        except Exception as e:
            logger.error(f"客户端 {self.client_id} 测试异常: {e}")
        
        finally:
            await self.disconnect()
    
    async def disconnect(self):
        """断开连接"""
        if self.writer:
            try:
                self.writer.close()
                await self.writer.wait_closed()
            except:
                pass
        
        self.stats['connected'] = False
        self.stats['end_time'] = time.time()
        
        logger.info(f"客户端 {self.client_id} 断开连接")
    
    def get_stats(self) -> Dict:
        """获取统计信息"""
        return self.stats.copy()


class SystemMonitor:
    """系统监控"""
    
    def __init__(self, interval: float = 1.0):
        self.interval = interval
        self.running = False
        self.cpu_usage: List[float] = []
        self.memory_usage: List[float] = []
        self.network_stats = {
            'bytes_sent': 0,
            'bytes_received': 0
        }
        self.start_network_stats = None
        
    def start(self):
        """启动监控"""
        self.running = True
        self.start_network_stats = psutil.net_io_counters()
        
        # 启动监控线程
        self.monitor_thread = threading.Thread(target=self._monitor_loop)
        self.monitor_thread.daemon = True
        self.monitor_thread.start()
    
    def stop(self):
        """停止监控"""
        self.running = False
        
        if hasattr(self, 'monitor_thread'):
            self.monitor_thread.join(timeout=1.0)
    
    def _monitor_loop(self):
        """监控循环"""
        while self.running:
            try:
                # CPU使用率
                cpu_percent = psutil.cpu_percent(interval=None)
                self.cpu_usage.append(cpu_percent)
                
                # 内存使用率
                memory = psutil.virtual_memory()
                self.memory_usage.append(memory.percent)
                
                # 网络统计
                if self.start_network_stats:
                    current_stats = psutil.net_io_counters()
                    self.network_stats['bytes_sent'] = current_stats.bytes_sent - self.start_network_stats.bytes_sent
                    self.network_stats['bytes_received'] = current_stats.bytes_recv - self.start_network_stats.bytes_recv
                
                time.sleep(self.interval)
                
            except Exception as e:
                logger.error(f"系统监控出错: {e}")
                time.sleep(1.0)
    
    def get_stats(self) -> Dict:
        """获取统计信息"""
        return {
            'cpu_usage': self.cpu_usage.copy(),
            'memory_usage': self.memory_usage.copy(),
            'network_stats': self.network_stats.copy()
        }


class PressureTester:
    """压力测试器"""
    
    def __init__(self, host: str = 'localhost', port: int = 2404):
        self.host = host
        self.port = port
        self.data_manager = DataManager()
        
        self.test_results: List[TestResult] = []
        self.current_test: Optional[TestResult] = None
        self.running = False
        
        # 回调函数
        self.on_test_start: Optional[Callable] = None
        self.on_test_complete: Optional[Callable] = None
        self.on_test_progress: Optional[Callable] = None
        
    async def run_test(self, config: TestConfig) -> TestResult:
        """运行压力测试"""
        if self.running:
            raise RuntimeError("已有测试正在进行")
        
        self.running = True
        self.current_test = TestResult(config, time.time(), 0)
        
        # 调用测试开始回调
        if self.on_test_start:
            await self.on_test_start(config)
        
        logger.info(f"开始压力测试: {config.name}")
        logger.info(f"客户端数量: {config.client_count}")
        logger.info(f"测试时长: {config.test_duration}秒")
        
        # 启动系统监控
        monitor = SystemMonitor()
        monitor.start()
        
        try:
            # 创建结果队列
            result_queue = Queue()
            
            # 创建客户端
            clients = []
            for i in range(config.client_count):
                client_id = f"test_client_{i+1}"
                client = PressureTestClient(client_id, self.host, self.port, config, result_queue)
                clients.append(client)
            
            # 启动客户端任务
            tasks = []
            for client in clients:
                task = asyncio.create_task(client.run_test())
                tasks.append(task)
            
            # 启动结果处理任务
            result_processor = asyncio.create_task(
                self._process_results(result_queue, config)
            )
            
            # 爬升阶段
            if config.ramp_up_time > 0:
                logger.info(f"开始爬升阶段，持续 {config.ramp_up_time} 秒")
                await asyncio.sleep(config.ramp_up_time)
            
            # 等待所有客户端完成
            await asyncio.gather(*tasks, return_exceptions=True)
            
            # 等待结果处理完成
            await result_processor
            
            # 完成测试
            self.current_test.end_time = time.time()
            
            # 获取系统监控统计
            monitor_stats = monitor.get_stats()
            self.current_test.cpu_usage = monitor_stats['cpu_usage']
            self.current_test.memory_usage = monitor_stats['memory_usage']
            self.current_test.network_bytes_sent = monitor_stats['network_stats']['bytes_sent']
            self.current_test.network_bytes_received = monitor_stats['network_stats']['bytes_received']
            
            # 添加到测试结果列表
            self.test_results.append(self.current_test)
            
            logger.info(f"压力测试完成: {config.name}")
            logger.info(f"总消息数: {self.current_test.total_messages}")
            logger.info(f"成功消息数: {self.current_test.successful_messages}")
            logger.info(f"失败消息数: {self.current_test.failed_messages}")
            
            # 调用测试完成回调
            if self.on_test_complete:
                await self.on_test_complete(self.current_test)
            
            return self.current_test
            
        except Exception as e:
            logger.error(f"压力测试异常: {e}")
            raise
        
        finally:
            self.running = False
            monitor.stop()
    
    async def _process_results(self, result_queue: Queue, config: TestConfig):
        """处理测试结果"""
        processed_count = 0
        
        while self.running:
            try:
                result = result_queue.get(timeout=1.0)
                
                if result['success']:
                    self.current_test.successful_messages += 1
                    self.current_test.response_times.append(result['response_time'])
                else:
                    self.current_test.failed_messages += 1
                    if 'error' in result:
                        self.current_test.errors.append(result['error'])
                
                self.current_test.total_messages += 1
                processed_count += 1
                
                # 调用进度回调
                if self.on_test_progress:
                    await self.on_test_progress(self.current_test)
                
                result_queue.task_done()
                
            except Empty:
                # 检查是否所有客户端都已完成
                if not self.running:
                    break
                continue
            except Exception as e:
                logger.error(f"处理测试结果时出错: {e}")
    
    async def run_multiple_tests(self, configs: List[TestConfig]) -> List[TestResult]:
        """运行多个测试"""
        results = []
        
        for config in configs:
            try:
                result = await self.run_test(config)
                results.append(result)
                
                # 测试间隔
                await asyncio.sleep(5)
                
            except Exception as e:
                logger.error(f"测试 {config.name} 失败: {e}")
        
        return results
    
    def get_test_results(self) -> List[TestResult]:
        """获取测试结果"""
        return self.test_results.copy()
    
    def get_latest_result(self) -> Optional[TestResult]:
        """获取最新的测试结果"""
        return self.current_test
    
    def export_results(self, filename: str):
        """导出测试结果"""
        results_data = {
            'test_results': [result.to_dict() for result in self.test_results],
            'export_time': time.time()
        }
        
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(results_data, f, indent=2, ensure_ascii=False)
        
        logger.info(f"测试结果已导出到: {filename}")
    
    def clear_results(self):
        """清除测试结果"""
        self.test_results.clear()
        self.current_test = None


class StressTestSuite:
    """压力测试套件"""
    
    def __init__(self, host: str = 'localhost', port: int = 2404):
        self.host = host
        self.port = port
        self.tester = PressureTester(host, port)
    
    def get_standard_tests(self) -> List[TestConfig]:
        """获取标准测试配置"""
        return [
            TestConfig(
                name="轻量级测试",
                client_count=5,
                test_duration=30,
                message_interval=2.0,
                ramp_up_time=5
            ),
            TestConfig(
                name="中等负载测试",
                client_count=20,
                test_duration=60,
                message_interval=1.0,
                ramp_up_time=10
            ),
            TestConfig(
                name="重负载测试",
                client_count=50,
                test_duration=120,
                message_interval=0.5,
                ramp_up_time=20
            ),
            TestConfig(
                name="连接数压力测试",
                client_count=100,
                test_duration=60,
                message_interval=1.0,
                ramp_up_time=30
            ),
            TestConfig(
                name="高频消息测试",
                client_count=10,
                test_duration=60,
                message_interval=0.1,
                ramp_up_time=5
            )
        ]
    
    async def run_standard_tests(self) -> List[TestResult]:
        """运行标准测试套件"""
        configs = self.get_standard_tests()
        logger.info(f"开始运行标准测试套件，共 {len(configs)} 个测试")
        
        results = await self.tester.run_multiple_tests(configs)
        
        logger.info("标准测试套件完成")
        for i, result in enumerate(results):
            logger.info(f"测试 {i+1}: {result.config.name}")
            logger.info(f"  成功率: {result.success_rate:.2f}%")
            logger.info(f"  平均响应时间: {result.avg_response_time:.3f}秒")
            logger.info(f"  吞吐量: {result.throughput:.2f} 消息/秒")
        
        return results
    
    async def run_custom_test(self, name: str, client_count: int, 
                             duration: int, interval: float = 1.0) -> TestResult:
        """运行自定义测试"""
        config = TestConfig(
            name=name,
            client_count=client_count,
            test_duration=duration,
            message_interval=interval
        )
        
        return await self.tester.run_test(config)