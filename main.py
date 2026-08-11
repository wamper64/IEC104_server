"""
IEC 60870-5-104协议服务端模拟器主程序
支持压力测试和JSON配置点表
"""

import asyncio
import argparse
import signal
import sys
import os
import logging
from pathlib import Path

# 添加src目录到路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from src.server import IEC104Server
from src.data_manager import DataManager
from src.pressure_test import StressTestSuite, TestConfig
from src.utils import (
    setup_logging, create_sample_config, save_config_to_file,
    load_config_from_file, print_test_header, print_test_result,
    create_test_report, Timer, is_port_available, find_available_port
)


class IEC104ServerApp:
    """104协议服务端应用程序"""
    
    def __init__(self):
        self.server: IEC104Server = None
        self.data_manager: DataManager = None
        self.test_suite: StressTestSuite = None
        self.running = False
        
        # 设置日志
        self.logger = setup_logging()
        
        # 设置信号处理
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)
    
    def _signal_handler(self, signum, frame):
        """信号处理器"""
        self.logger.info(f"收到信号 {signum}，正在关闭服务...")
        asyncio.create_task(self.stop())
    
    async def start_server(self, config_file: str, host: str = '0.0.0.0', 
                          port: int = 2404, common_address: int = 1):
        """启动服务端"""
        try:
            # 检查端口是否可用
            if not is_port_available(port):
                self.logger.warning(f"端口 {port} 被占用，正在查找可用端口...")
                port = find_available_port(port)
                self.logger.info(f"使用端口: {port}")
            
            # 加载配置
            self.data_manager = DataManager(config_file)
            
            # 创建服务端
            self.server = IEC104Server(
                host=host,
                port=port,
                common_address=common_address,
                data_manager=self.data_manager
            )
            
            # 设置回调函数
            self.server.on_client_connected = self._on_client_connected
            self.server.on_client_disconnected = self._on_client_disconnected
            self.server.on_data_received = self._on_data_received
            
            # 创建测试套件
            self.test_suite = StressTestSuite(host, port)
            self.test_suite.tester.on_test_start = self._on_test_start
            self.test_suite.tester.on_test_complete = self._on_test_complete
            self.test_suite.tester.on_test_progress = self._on_test_progress
            
            self.running = True
            self.logger.info("正在启动104协议服务端...")
            
            # 启动服务端
            await self.server.start()
            
        except Exception as e:
            self.logger.error(f"启动服务端失败: {e}")
            raise
    
    async def stop(self):
        """停止服务端"""
        if not self.running:
            return
        
        self.running = False
        self.logger.info("正在停止104协议服务端...")
        
        if self.server:
            await self.server.stop()
        
        self.logger.info("104协议服务端已停止")
    
    async def run_pressure_test(self, test_type: str = "standard", 
                               client_count: int = 10, duration: int = 60,
                               interval: float = 1.0):
        """运行压力测试"""
        if not self.test_suite:
            self.logger.error("测试套件未初始化")
            return
        
        try:
            if test_type == "standard":
                # 运行标准测试套件
                results = await self.test_suite.run_standard_tests()
                
                # 生成测试报告
                if results:
                    results_dict = [result.to_dict() for result in results]
                    create_test_report(results_dict)
                    
            elif test_type == "custom":
                # 运行自定义测试
                result = await self.test_suite.run_custom_test(
                    name=f"自定义测试_{client_count}客户端_{duration}秒",
                    client_count=client_count,
                    duration=duration,
                    interval=interval
                )
                
                # 生成测试报告
                create_test_report([result.to_dict()])
                
            else:
                self.logger.error(f"未知的测试类型: {test_type}")
                
        except Exception as e:
            self.logger.error(f"运行压力测试失败: {e}")
    
    def show_status(self):
        """显示服务状态"""
        if not self.server:
            print("服务端未运行")
            return
        
        stats = self.server.get_stats()
        client_info = self.server.get_client_info()
        point_status = self.data_manager.get_point_status()
        
        print(f"\n{Fore.CYAN}=== 服务端状态 ===")
        print(f"{Fore.YELLOW}监听地址: {self.server.host}:{self.server.port}")
        print(f"{Fore.YELLOW}公共地址: {self.server.common_address}")
        print(f"{Fore.YELLOW}运行时间: {format_duration(stats['uptime'])}")
        print(f"{Fore.YELLOW}总连接数: {stats['total_connections']}")
        print(f"{Fore.YELLOW}当前连接数: {stats['active_connections']}")
        print(f"{Fore.YELLOW}发送消息数: {stats['messages_sent']}")
        print(f"{Fore.YELLOW}接收消息数: {stats['messages_received']}")
        print(f"{Fore.YELLOW}发送字节数: {format_bytes(stats['bytes_sent'])}")
        print(f"{Fore.YELLOW}接收字节数: {format_bytes(stats['bytes_received'])}")
        
        print(f"\n{Fore.CYAN}=== 数据点状态 ===")
        print(f"{Fore.YELLOW}总数据点: {point_status['total_points']}")
        print(f"{Fore.YELLOW}遥测点: {point_status['telemetry_points']}")
        print(f"{Fore.YELLOW}遥信点: {point_status['teleindication_points']}")
        print(f"{Fore.YELLOW}遥控点: {point_status['telecontrol_points']}")
        
        print(f"\n{Fore.CYAN}=== 客户端连接 ===")
        for client in client_info:
            print(f"{Fore.YELLOW}  {client['client_id']}: {client['remote_address']} "
                  f"(活动: {'是' if client['is_active'] else '否'})")
    
    async def _on_client_connected(self, client_info):
        """客户端连接回调"""
        self.logger.info(f"客户端连接: {client_info.client_id} ({client_info.remote_address})")
    
    async def _on_client_disconnected(self, client_info):
        """客户端断开回调"""
        self.logger.info(f"客户端断开: {client_info.client_id}")
    
    async def _on_data_received(self, client_info, frame):
        """数据接收回调"""
        # 可以在这里处理特定的数据
        pass
    
    async def _on_test_start(self, config: TestConfig):
        """测试开始回调"""
        print_test_header(config.name)
    
    async def _on_test_complete(self, result):
        """测试完成回调"""
        print_test_result(result.to_dict())
    
    async def _on_test_progress(self, result):
        """测试进度回调"""
        # 可以在这里显示进度
        pass


def main():
    """主函数"""
    parser = argparse.ArgumentParser(description='IEC 60870-5-104协议服务端模拟器')
    parser.add_argument('--host', default='0.0.0.0', help='监听地址 (默认: 0.0.0.0)')
    parser.add_argument('--port', type=int, default=2404, help='监听端口 (默认: 2404)')
    parser.add_argument('--common-address', type=int, default=1, help='公共地址 (默认: 1)')
    parser.add_argument('--config', required=True, help='配置文件路径')
    parser.add_argument('--log-level', choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'], 
                       default='INFO', help='日志级别 (默认: INFO)')
    parser.add_argument('--log-file', help='日志文件路径')
    
    subparsers = parser.add_subparsers(dest='command', help='可用命令')
    
    # 启动服务端命令
    server_parser = subparsers.add_parser('server', help='启动服务端')
    server_parser.add_argument('--create-config', action='store_true', 
                              help='创建示例配置文件')
    
    # 压力测试命令
    test_parser = subparsers.add_parser('test', help='运行压力测试')
    test_parser.add_argument('--type', choices=['standard', 'custom'], 
                            default='standard', help='测试类型 (默认: standard)')
    test_parser.add_argument('--clients', type=int, default=10, 
                            help='客户端数量 (默认: 10)')
    test_parser.add_argument('--duration', type=int, default=60, 
                            help='测试持续时间 (秒) (默认: 60)')
    test_parser.add_argument('--interval', type=float, default=1.0, 
                            help='消息发送间隔 (秒) (默认: 1.0)')
    
    # 状态查询命令
    status_parser = subparsers.add_parser('status', help='显示服务状态')
    
    args = parser.parse_args()
    
    # 如果没有指定命令，默认为server
    if not args.command:
        args.command = 'server'
    
    # 创建应用实例
    app = IEC104ServerApp()
    
    # 设置日志
    log_file = args.log_file if args.log_file else None
    setup_logging(args.log_level, file_output=bool(log_file), filename=log_file)
    
    try:
        if args.command == 'server':
            # 创建示例配置文件
            if args.create_config:
                config = create_sample_config()
                save_config_to_file(config, args.config)
                return
            
            # 检查配置文件是否存在
            if not Path(args.config).exists():
                print(f"{Fore.RED}配置文件不存在: {args.config}")
                print(f"{Fore.YELLOW}使用 --create-config 选项创建示例配置文件")
                return
            
            # 启动服务端
            asyncio.run(app.start_server(
                config_file=args.config,
                host=args.host,
                port=args.port,
                common_address=args.common_address
            ))
            
        elif args.command == 'test':
            # 检查配置文件是否存在
            if not Path(args.config).exists():
                print(f"{Fore.RED}配置文件不存在: {args.config}")
                return
            
            # 先启动服务端
            async def run_test():
                await app.start_server(
                    config_file=args.config,
                    host=args.host,
                    port=args.port,
                    common_address=args.common_address
                )
                
                # 等待服务端启动
                await asyncio.sleep(2)
                
                # 运行压力测试
                await app.run_pressure_test(
                    test_type=args.type,
                    client_count=args.clients,
                    duration=args.duration,
                    interval=args.interval
                )
                
                # 停止服务端
                await app.stop()
            
            asyncio.run(run_test())
            
        elif args.command == 'status':
            # 显示服务状态
            app.show_status()
            
        else:
            parser.print_help()
            
    except KeyboardInterrupt:
        print(f"\n{Fore.YELLOW}程序被用户中断")
    except Exception as e:
        print(f"{Fore.RED}程序异常: {e}")
        logging.error(f"程序异常: {e}", exc_info=True)


if __name__ == '__main__':
    main()